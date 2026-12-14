from datetime import date
from zoneinfo import ZoneInfo
from hashlib import sha256
import json
from math import log1p
from typing import Literal
from uuid import UUID
from pydantic import Field
from services.db import Jsonb
from services.contracts import StrictModel
from services.db import connect,snapshot_history
from services import bonds
from engine.curves import Curve, bootstrap, ktb_curve, standard_price, fit_quotes, pv, risk, z_spread
from engine.strategy import carry, zero_carry, weights, years, backtest
from engine.bonds import Terms, cashflows, evaluate, shift_month, PROFILES, discounted

VERSION='curve-research-1.0'
Market=Literal['KR','KTB','US','T06']
KTB_MODEL='KTB-ECOS-3pct-semiannual-v1'
class Selection(StrictModel):
    market: Market
    snapshot_id: UUID|None=None
    day: date|None=None
    model: Literal['NS','NSS','points']='NS'
    overlays: list[date]|None=Field(default=None,max_length=3)

class Shock(StrictModel):
    years: float=Field(gt=0,le=100,allow_inf_nan=False)
    bp: float=Field(ge=-2000,le=2000,allow_inf_nan=False)

class Scenario(StrictModel):
    curve_id:str=Field(max_length=80)
    nodes:list[Shock]=Field(min_length=1,max_length=32)
    spread_shock_bp:float=Field(default=0,ge=-2000,le=2000,allow_inf_nan=False)

class Compare(StrictModel):
    curve_id:str=Field(max_length=80)
    scenario_id:str|None=Field(default=None,max_length=80)
    months:int=Field(default=12,ge=1,le=600)
    horizon:date|None=None
    tenor:float=Field(default=2,ge=.1,le=50,allow_inf_nan=False)
    funding_principal:float|None=Field(default=None,ge=0,le=10000,allow_inf_nan=False)
    funding_pct:float=Field(default=0,ge=-20,le=100,allow_inf_nan=False)
    reinvest_pct:float=Field(default=0,ge=-20,le=100,allow_inf_nan=False)
    cost:float=Field(default=0,ge=0,le=100,allow_inf_nan=False)
    spread_bp:float=Field(default=0,ge=-2000,le=2000,allow_inf_nan=False)
    dirty:float|None=Field(default=None,gt=0,le=10000,allow_inf_nan=False)
    bond_id:str|None=Field(default=None,max_length=90)
    version_id:int|None=Field(default=None,gt=0)
    settlement:date|None=None

class Backtest(StrictModel):
    curve_id:str=Field(max_length=80)
    start:date
    end:date
    short:float=Field(default=2,ge=.25,le=29,allow_inf_nan=False)
    target:float=Field(default=5,ge=.25,le=29,allow_inf_nan=False)
    long:float=Field(default=8,ge=.25,le=29,allow_inf_nan=False)
    tilt:float=Field(default=0,ge=-29,le=29,allow_inf_nan=False)
    fee_bp:float=Field(default=1,ge=0,le=100,allow_inf_nan=False)


def record(kind,inputs):
    value={'version':VERSION,**inputs}
    if kind=='curve' and inputs.get('market')=='KTB':
        value['discount_model']=KTB_MODEL
    ident=kind+'-'+sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
    with connect() as conn:
        conn.execute('INSERT INTO curve_artifact(id,kind,inputs) VALUES(?,?,?) ON CONFLICT DO NOTHING',
                     (ident,kind,Jsonb(value)))
    return ident


def read(kind,ident):
    with connect() as conn:
        row=conn.execute('SELECT inputs FROM curve_artifact WHERE id=? AND kind=?',(ident,kind)).fetchone()
    if not row:raise LookupError('이 브라우저에 저장된 커브 또는 시나리오가 없습니다. 최신 자료로 갱신하세요.')
    data=dict(row['inputs'])
    if data.pop('version')!=VERSION:raise ValueError('계산 엔진 버전 불일치')
    if kind=='curve' and data.get('market')=='KTB' and data.pop('discount_model',None)!=KTB_MODEL:
        raise ValueError('국고채 할인모형 버전 불일치')
    return data


def history(selection,point_in_time_marks=False):
    if selection.market=='T06':
        if selection.snapshot_id:raise ValueError('합성 커브와 실측 스냅숏을 분리하세요')
        return {date(2024,1,15):[(1.,.03),(2.,.04)]},None
    if not selection.snapshot_id:raise ValueError('실제 시장 스냅숏이 필요합니다')
    return snapshot_history(selection.snapshot_id,'KR' if selection.market=='KTB' else selection.market)


def construct(market,quotes):
    if market=='KR':return None,[], '지표채 YTM · 관측 전용'
    if market=='KTB':
        try:
            curve,errors=ktb_curve(quotes)
        except (ValueError, OverflowError):
            return None,[], '국고채 8개 만기 또는 표준채 재가격 검증 미충족'
        return curve,errors,'ECOS 지표채 YTM · 표준채 할인모형 v1'
    if market=='T06':
        return Curve(tuple(t for t,_ in quotes),tuple(-t*log1p(r) for t,r in quotes)),[],'연복리 제로 검산'
    par=[(t,r) for t,r in quotes if t>=.5]
    if not par or par[0][0]!=.5 or len(par)<3:return None,[],'반기 파 노드 부족'
    try:
        curve,errors=bootstrap(par)
        return curve,errors,'반기 가상 파채 재가격 통과'
    except ValueError:return None,[],'파채 재가격 기준 미달'


def build(selection,full=True):
    hist,snap=history(selection)
    if not hist:raise ValueError('선택한 스냅숏에 해당 시장 관측이 없습니다')
    day=selection.day or max(hist)
    if day not in hist:raise ValueError('선택일에 관측이 없습니다')
    quotes=hist[day]
    curve,errors,reason=construct(selection.market,quotes)
    inputs=selection.model_dump(mode='json')|{'day':day.isoformat()}
    ident=record('curve',inputs)
    if not full:return day,curve,snap
    previous=sorted((d for d in hist if d<day),reverse=True)
    dates=previous[:1] if selection.overlays is None else selection.overlays
    if any(d not in hist or d>=day for d in dates):raise ValueError('비교일은 관측이 있는 과거 날짜여야 합니다')
    def points(q):return [dict(years=t,rate_pct=100*r) for t,r in q]
    comparisons=[]
    for d in dates:
        old=dict(hist[d])
        changes=[dict(years=t,bp=(r-old[t])*10000) for t,r in quotes if t in old]
        shape='공통 만기 부족'
        if len(changes)>=2:
            slope=changes[-1]['bp']-changes[0]['bp']
            shape='스티프닝' if slope>.01 else '플래트닝' if slope<-.01 else '평행'
            moves=[x['bp'] for x in changes]
            direction='약세' if min(moves)>=0 and max(moves)>.01 else '강세' if max(moves)<=0 and min(moves)<-.01 else '혼조/보합'
            shape=direction+' · '+shape
        comparisons.append(dict(day=d,points=points(hist[d]),changes=changes,shape=shape))
    par=selection.market=='US'
    smooth=fit_quotes([(t,r) for t,r in quotes if not par or t>=.5],selection.model,par)
    return dict(id=ident,version=VERSION,market=selection.market,day=day,currency='USD' if par else 'KRW',
                namespace='synthetic' if selection.market=='T06' else 'actual',source={'KTB':'한국은행 ECOS','KR':'한국은행 ECOS','US':'U.S. Treasury','T06':'T06 합성 검산'}[selection.market],
                quote_kind={'KTB':'국고채 모형 할인곡선','KR':'지표채 YTM','US':'공표 파금리','T06':'연복리 제로'}[selection.market],
                mode=snap['mode'] if snap else 'synthetic',days=sorted(hist,reverse=True),points=points(quotes),
                snapshot_id=selection.snapshot_id,knowledge_cutoff=snap['knowledge_cutoff'] if snap else None,
                overlays=comparisons,fit=smooth,approved=bool(curve),reason=reason,
                calibration=[dict(years=t,price=standard_price(t,y),error=e)
                             for (t,y),e in zip(sorted(quotes),errors)] if selection.market=='KTB' else [],
                nodes=curve.nodes() if curve else [],max_price_error=max(map(abs,errors),default=None))


def baseline(ident):
    selection=Selection(**read('curve',ident))
    day,curve,snap=build(selection,False)
    if not curve:raise ValueError('승인된 할인곡선이 필요합니다')
    return selection,day,curve,snap


def scenario(request):
    selection,day,curve,_=baseline(request.curve_id)
    nodes=sorted((s.years,s.bp) for s in request.nodes)
    if len(set(t for t,_ in nodes))!=len(nodes) or nodes[-1][0]>curve.times[-1]:
        raise ValueError('충격 노드 중복 또는 지원 만기 초과')
    inputs=request.model_dump(mode='json')
    return dict(id=record('scenario',inputs),day=day,market=selection.market,**inputs)


def compare(request):
    selection,day,curve,snap=baseline(request.curve_id)
    if request.settlement and request.settlement!=day:raise ValueError('결제일과 커브 관측일 불일치')
    scenario_data=read('scenario',request.scenario_id) if request.scenario_id else None
    if scenario_data and scenario_data['curve_id']!=request.curve_id:raise ValueError('시장·관측일·기준 커브가 다른 시나리오')
    nodes=sorted((s['years'],s['bp']) for s in scenario_data['nodes']) if scenario_data else []
    shift=scenario_data['spread_shock_bp'] if scenario_data else 0.
    horizon=request.horizon or shift_month(day,request.months,False)
    if not day<horizon<=shift_month(day,600,False):raise ValueError('보유 종료일 범위 오류')
    months=(horizon.year-day.year)*12+horizon.month-day.month
    if shift_month(day,months,False)>horizon:months-=1
    left_anchor=shift_month(day,months,False)
    right_anchor=shift_month(day,months+1,False)
    # Virtual zero tenor is measured on the same monthly grid for either input method.
    h=(months+(horizon-left_anchor).days/(right_anchor-left_anchor).days)/12
    terms=None
    if request.bond_id:
        if not request.version_id:raise ValueError('종목 조건 버전이 필요합니다')
        row=bonds.detail(request.bond_id,request.version_id)
        if (row['currency']!=('USD' if selection.market=='US' else 'KRW')
                or row['namespace']!=('synthetic' if selection.market=='T06' else 'actual')
                or (snap and row['available_at']>snap['knowledge_cutoff'])):
            raise ValueError('종목 통화·자료 구분·가용시각을 확인하세요')
        terms=Terms(row['issue'],row['accrual'],row['maturity'],float(row['coupon_pct'])/100,
                    row['frequency'],row['profile'],row['currency'])
        cf,_=cashflows(terms,day)
        flows=[(r['years'],r['coupon']+r['principal']) for r in cf]
    else:flows=[(request.tenor,100.)]
    spread=request.spread_bp if request.dirty is None else z_spread(curve,flows,request.dirty)
    exposure=risk(curve,flows,nodes,spread,shift)
    args=request.funding_pct,request.reinvest_pct,request.cost
    if terms:
        y=evaluate(terms,day,'dirty',exposure['base'])['ytm_pct']/100
        left=cashflows(terms,horizon)[0] if horizon<terms.maturity else []
        fixed=sum(p for p,*_ in discounted(left,terms.frequency,PROFILES[terms.profile][1],y)) if left else 0.
        realized=[(years(r['payment'],horizon),r['coupon']+r['principal']) for r in cf if r['payment']<=horizon]
        remaining=[(r['years'],r['coupon']+r['principal']) for r in left]
        attribution=carry(curve,flows,years(day,horizon),remaining,realized,fixed,*args,nodes,spread,shift,request.funding_principal)
    else:attribution=zero_carry(curve,request.tenor,h,*args,nodes,spread,shift,request.funding_principal)
    return dict(curve_id=request.curve_id,scenario_id=request.scenario_id,bond_id=request.bond_id,
                version_id=request.version_id,day=day,horizon=horizon,risk=exposure,carry=attribution)


def run_backtest(request):
    selection=Selection(**read('curve',request.curve_id))
    if selection.market not in ('US','KTB'):
        raise ValueError('국고채 모형 또는 미국 파금리 할인곡선을 선택하세요')
    market='KR' if selection.market=='KTB' else 'US'
    hist,snap=history(selection,point_in_time_marks=True)
    if request.start>=request.end or request.end>selection.day:raise ValueError('커브 기준일까지의 기간을 선택하세요')
    daily={}
    excluded=[]
    target=request.target+request.tilt
    weights('barbell',request.short,target,request.long)
    for day,q in hist.items():
        if request.start<=day<=request.end:
            curve,_,_=construct(selection.market,q)
            if curve and curve.times[-1]>request.long:
                daily[day]=curve
            else:
                excluded.append(day)
    if not daily or selection.day not in hist:
        raise ValueError('기간 내 할인곡선을 구성할 수 없습니다')
    if selection.market=='KTB' and not construct('KTB',hist[selection.day])[0]:
        raise ValueError('기준일 국고채 할인곡선 검증 미충족')
    results=[]
    for k in ('bullet','barbell','ladder'):
        net=backtest(daily,k,request.short,target,request.long,request.fee_bp,market)
        gross=backtest(daily,k,request.short,target,request.long,0.,market) if request.fee_bp else net
        if not net['trades']:
            raise ValueError('월말 신호와 다음 영업일 체결이 가능한 기간을 선택하세요')
        results.append(dict(net,gross_return_pct=gross['return_pct'],target_duration=target))
    return dict(id=record('backtest',request.model_dump(mode='json')),mode=snap['mode'],
                market=market,first=min(daily),last=max(daily),excluded=sorted(excluded),
                valuation=KTB_MODEL if market=='KR' else '미 재무부 가상 파채',results=results)
