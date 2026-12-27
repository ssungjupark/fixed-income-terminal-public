"""KTB relative value. Same module on the private API and in the browser worker."""
from datetime import date, timedelta, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from math import expm1, fsum, isfinite, log1p
from statistics import fmean, stdev
from typing import Literal
from hashlib import sha256
import json
import re

from pydantic import Field
from scipy.optimize import brentq
from engine.bonds import Terms, cashflows
from engine.curves import ktb_curve
from engine.market import business_gap
from services.contracts import StrictModel
from services.ktb_trades import settlement, trading_day

MODEL = 'KTB-RV-1.1 · ECOS 3% 반기 모형'
GROSS = 100_000_000
SEOUL = timezone(timedelta(hours=9))


from uuid import UUID


class Paper(StrictModel):
    book_id: UUID
    ticket: UUID | None=None
    version: int=Field(default=0,ge=0)
    side: Literal[1,-1]
    gross: int=Field(ge=10000,le=1000000000000)
    signal: date
    exit_signal: date | None=None
    mark_day: date | None=None
    commit: bool=False
    token: str=Field(default='',max_length=64)


class Settings(StrictModel):
    paper: Paper | None=None
    start: date
    end: date
    market: Literal['KTS','일반채권']='KTS'
    a: str=Field(default='KTB-04125-3109-0500',max_length=40)
    b: str=Field(default='KTB-04500-5609-3000',max_length=40)
    window: int=Field(default=20,ge=5,le=120)
    entry: float=Field(default=1.5,gt=0,le=8,allow_inf_nan=False)
    exit: float=Field(default=.25,ge=0,le=5,allow_inf_nan=False)
    hold: int=Field(default=20,ge=1,le=365)
    fee: float=Field(default=1,ge=0,le=500,allow_inf_nan=False)
    funding: float=Field(default=.5,ge=-10,le=50,allow_inf_nan=False)
    borrow: float=Field(default=.25,ge=0,le=50,allow_inf_nan=False)
    volume: int=Field(default=0,ge=0,le=9007199254740991)


def validate(p):
    if not 0<=(p.end-p.start).days<=730 or p.end>=datetime.now(SEOUL).date():
        raise ValueError('어제까지 최대 730일 차이의 기간을 선택하세요.')
    if p.a==p.b or p.entry<=p.exit:
        raise ValueError('서로 다른 종목을 고르고 진입 기준을 청산 기준보다 크게 지정하세요.')


def risk_metrics(terms, settle, curve, market_pct, close):
    """Actual/Actual regular coupon periods; first discount simple, remainder semiannual."""
    flows,_=cashflows(terms,settle)
    first=flows[0]['years']
    n=len(flows)
    c=flows[0]['coupon']

    def price(rate):
        x=-log1p(rate*.5)
        coupons=expm1(n*x)/expm1(x) if x else n
        return (c*coupons+100*(1+expm1((n-1)*x)))/(1+rate*first)

    y=market_pct/100
    dv01=(price(y-.0001)-price(y+.0001))*50
    if not isfinite(dv01) or dv01<=0 or abs(price(y)*100-close)>1+2*dv01:
        raise ValueError('Dirty 단가·YTM 검증 실패')
    if curve is None:
        return dv01,None
    target=fsum((f['principal']+f['coupon'])*curve.df(f['years']) for f in flows)
    fair=brentq(lambda r: price(r)-target,-.20,1.,xtol=1e-13)*100
    return dv01,fair


def valid_isin(code):
    if not re.fullmatch('KR[A-Z0-9]{9}[0-9]',code):
        return False
    digits=''.join(str(int(c,36)) for c in code)
    return sum(sum(divmod(int(c)*(i%2+1),10)) for i,c in enumerate(digits[::-1]))%10==0


def zscore(history, value, window):
    if value is None or len(history)<window:
        return None
    prev=history[-window:]
    sd=stdev(prev)
    return (value-fmean(prev))/sd if sd>1e-8 else None


def series(p, group, curves):
    terms=group['terms']
    code=group['id']
    _,coupon,maturity,tenor=code.split('-')
    pattern=rf'국고(?:채권|채)?{coupon}-{maturity}(?:\(\d{{2}}-\d{{1,2}}\))?'
    if (terms.profile!='KTB_ISSUE_MODEL' or terms.currency!='KRW' or terms.frequency!=2 or
            abs(terms.coupon*100000-int(coupon))>1e-6 or terms.maturity.strftime('%y%m')!=maturity):
        raise ValueError('국고채 발행조건 불일치')
    result={}
    seen=set()
    skipped=0
    ref=group.get('isin')
    name=group['name']
    for row in group['rows']:
        d=date.fromisoformat(row['basDt'])
        if not p.start<=d<=p.end:
            continue
        isin=row['isinCd']
        if (not valid_isin(isin) or ref and ref!=isin or d in seen or not trading_day(d)
                or row['mrktCtg']!=p.market or d<terms.issue or not re.fullmatch(pattern,''.join(row['itmsNm'].split()))
                or p.market=='KTS' and float(row['xpYrCnt'])!=int(tenor)//100):
            raise ValueError('원천 종목·시장·거래일 대사 실패')
        seen.add(d)
        ref=isin
        name=row['itmsNm']
        settle=settlement(d,p.market)
        qty=Decimal(row['trqu'])
        if not qty.is_finite() or qty<0 or int(qty)!=qty:
            raise ValueError('원천 거래량 오류')
        if not qty or settle>=terms.maturity:
            skipped+=1
            continue
        price=float(row['clprPrc'])
        y=float(row['clprBnfRt'])
        if not (0<float(row['loprPrc'])<=price<=float(row['hiprPrc']) and -20<y<100):
            raise ValueError('원천 고저가·종가 오류')
        try:
            dv01,fair=risk_metrics(terms,settle,curves.get(d),y,price)
        except ValueError:
            skipped+=1
            continue
        result[d]=dict(day=d,settle=settle,price=price,volume=str(int(qty)),ytm=y,fair=fair,
                       gap=None if fair is None else (y-fair)*100,dv01=dv01,tenor=int(tenor)//100,
                       kind=row.get('itmsCtg') or '—',years=(terms.maturity-settle).days/365.25)
    hist=[]
    for day in sorted(result):
        q=result[day]
        q['z']=zscore(hist,q['gap'],p.window)
        if q['gap'] is not None:
            hist.append(q['gap'])
    return dict(id=code,name=name,isin=ref,terms=terms,points=result,excluded=skipped,checked=group.get('checked'))


def round_won(amount):
    return int(Decimal(str(amount)).quantize(Decimal('1'),rounding=ROUND_HALF_UP))


def fill(signal, left, right, day, p, gross=GROSS):
    # Sizes use only the signal close. No resizing with future execution marks.
    da,db=left['points'][signal]['dv01'],right['points'][signal]['dv01']
    a=round_won(gross*db/(da+db))
    b=gross-a
    if min(a,b)<=0:
        raise ValueError('DV01 헤지 비중을 확인하세요.')
    buys=[]
    for bond,size in ((left,a),(right,b)):
        q=bond['points'][day]
        legs,_=cashflows(bond['terms'],q['settle'])
        buys.append(dict(face=size,price=q['price'],value=q['price']*size/10000,
                         flows=[(f['payment'],f['coupon']*size/100) for f in legs]))
    return dict(signal=signal,entry=day,start=left['points'][day]['settle'],long=left['name'],short=right['name'],
                long_face=a,short_face=b,long_price=buys[0]['price'],short_price=buys[1]['price'],
                net_dv01=(da*a-db*b)/10000,legs=buys)


def mark(trade, day, long, short, closing, p):
    settled=long['settle']
    days=(settled-trade['start']).days
    movement=coupon=fees=0
    for sign,leg,q in zip((1,-1),trade['legs'],(long,short)):
        value=q['price']*leg['face']/10000
        movement+=sign*(value-leg['value'])
        coupon+=sign*fsum(c for d,c in leg['flows'] if d<=settled)
        fees+=round_won(leg['value']*p.fee/10000)
        if closing:
            fees+=round_won(value*p.fee/10000)
    funding=round_won((trade['legs'][0]['value']*p.funding+trade['legs'][1]['value']*p.borrow)*days/36500)
    return dict(price_pnl=movement,coupon=coupon,fees=fees,funding=funding,pnl=movement+coupon-fees-funding)


def pairs(p, a, b):
    common=sorted(a['points'].keys() & b['points'].keys())
    hist,rows,trades=[],[],[]
    position=order=None
    realized=expired=0
    peak=nav=100.
    draw=0.
    for d in common:
        x,y=a['points'][d],b['points'][d]
        diff=None if x['gap'] is None or y['gap'] is None else x['gap']-y['gap']
        z=zscore(hist,diff,p.window)
        if diff is not None:
            hist.append(diff)
        action=''
        # T+1 publication, one further business day of buffer. A trade is never
        # conditioned on its own closing volume except that both legs must trade.
        if order:
            lag=business_gap(order['day'],d,'KR')
            if lag>5 and not position:
                expired+=1
                order=None
            elif lag>=2:
                if position:
                    action='청산'
                else:
                    left,right=(a,b) if order['side']==1 else (b,a)
                    position=fill(order['day'],left,right,d,p)
                    position['side']=order['side']
                    action='A 매수' if order['side']==1 else 'B 매수'
                    order=None
        unrealized=0
        if position:
            long,short=(x,y) if position['side']==1 else (y,x)
            closing=action=='청산'
            stats=mark(position,d,long,short,closing,p)
            if closing:
                position.pop('legs')
                position.pop('mark_pnl',None)
                trades.append(dict(position,exit_signal=order['day'],exit=d,reason=order['reason'],
                                   long_exit=long['price'],short_exit=short['price'],**stats))
                realized+=stats['pnl']
                order=position=None
            else:
                unrealized=stats['pnl']
                position['mark_pnl']=unrealized
        nav=100+100*(realized+unrealized)/GROSS
        peak=max(peak,nav)
        draw=min(draw,100*(nav/peak-1))
        liquid=min(int(x['volume']),int(y['volume']))>=p.volume
        if not order and not action:
            if position:
                if z is not None and z*position['side']<=p.exit:
                    order=dict(day=d,reason='평균 회귀')
                elif (d-position['entry']).days>=p.hold:
                    order=dict(day=d,reason='보유 기한')
            elif z is not None and abs(z)>=p.entry and liquid:
                order=dict(day=d,side=1 if z>0 else -1,reason='진입')
        rows.append(dict(day=d,spread=(x['ytm']-y['ytm'])*100,gap=diff,z=z,nav=nav,
                         action=action or (order['reason']+' 신호' if order and order['day']==d else ''),
                         a_price=x['price'],b_price=y['price'],a_vol=x['volume'],b_vol=y['volume']))
    if position:
        position.pop('legs')
    tail=business_gap(common[-1],p.end,'KR') if common else None
    gaps=[business_gap(x,y,'KR')-1 for x,y in zip(common,common[1:])]
    return dict(rows=rows,trades=trades,realized=realized,open=position,order=order,expired=expired,
                stale=tail,longest_gap=max(gaps,default=0),
                net_pct=nav-100 if trades or position else None,mdd=draw if trades or position else None,
                common=len(common),priced=len(hist),gross=GROSS,
                missing=business_gap(p.start-timedelta(days=1),p.end,'KR')-len(common))


def stress(p,a,b):
    # Rerun the entire fixed-face path so every order is rounded separately,
    # including entries still open at the last common observation.
    main=pairs(p,a,b)
    sensitivity=[]
    if main['net_pct'] is not None:
        for fee in sorted({0.,1.,2.,5.,p.fee}):
            trial=main if fee==p.fee else pairs(p.model_copy(update={'fee':fee}),a,b)
            net=trial['realized']+(trial['open']['mark_pnl'] if trial['open'] else 0)
            sensitivity.append(dict(fee=fee,net=net,mdd=trial['mdd'],net_pct=trial['net_pct'],
                                    cost=sensitivity[0]['net']-net if sensitivity else 0.))
    main['sensitivity']=sensitivity
    return main


def run(p,groups,history):
    validate(p)
    by_day={date.fromisoformat(d) if isinstance(d,str) else d:v for d,v in history.items()}
    by_day={d:v for d,v in by_day.items() if p.start<=d<=p.end}
    curves={}
    errors=[]
    days={date.fromisoformat(r['basDt']) for g in groups for r in g['rows']}
    for d in sorted(days):
        if d not in by_day or not p.start<=d<=p.end:
            continue
        try:
            curve,err=ktb_curve(by_day[d])
        except ValueError:
            continue
        curves[d]=curve
        errors.append(max(map(abs,err)))
    if not curves:
        raise ValueError('금융위 거래일과 일치하는 ECOS 8개 만기 자료가 없습니다. 기간을 늘리거나 원천을 갱신하세요.')
    universe={g['id']:series(p,g,curves) for g in groups}
    if len(universe)!=len(groups):
        raise ValueError('중복 종목입니다.')
    if p.paper:
        from services.rv_book import execute
        return execute(p,universe)
    asof=max((d for item in universe.values() for d,q in item['points'].items() if q['gap'] is not None),default=None)
    if not asof:
        raise ValueError('종가와 공시 수익률을 검증한 종목이 없습니다.')
    screen=[]
    for code,item in universe.items():
        pts=item['points']
        last=pts.get(asof)
        active=bool(last and int(last['volume'])>=p.volume)
        z=last['z'] if last else None
        label=('당일 미관측' if not last else '거래량 미달' if not active else '표본 부족' if z is None
               else '저평가 후보' if z>=p.entry and last['gap']>0 else '고평가 후보' if z<=-p.entry and last['gap']<0 else '중립')
        screen.append(dict(id=code,name=item['name'],isin=item['isin'],q=last,label=label,
                           recent=max(pts,default=None),count=len(pts),excluded=item['excluded'],checked=item['checked'],
                           history=[dict(day=d,gap=v['gap'],z=v['z']) for d,v in sorted(pts.items())]))
    screen.sort(key=lambda v:v['q']['years'] if v['q'] else 1000)
    matched=[]
    if p.market=='KTS':
        for item in universe.values():
            for other in universe.values():
                if item==other:continue
                for d in sorted(item['points'].keys() & other['points'].keys(),reverse=True):
                    a,b=item['points'][d],other['points'][d]
                    if a['kind']=='경과' and b['kind']=='지표' and a['tenor']==b['tenor']:
                        matched.append(dict(day=d,off=item['name'],on=other['name'],tenor=a['tenor'],bp=100*(a['ytm']-b['ytm'])))
    pair=stress(p,universe[p.a],universe[p.b]) if p.a in universe and p.b in universe else None
    fingerprint=sha256(json.dumps([MODEL,p.model_dump(mode='json'),sorted(
        (k,repr(v['terms']),v['isin'],sorted(v['points'].items())) for k,v in universe.items())],sort_keys=True,default=str).encode()).hexdigest()
    return dict(asof=asof,model=MODEL,screen=screen,pair=pair,matched=sorted(matched,key=lambda v:v['day'],reverse=True),
                curve_days=len(curves),max_error=max(errors),fingerprint=fingerprint,
                latest_curve=max(by_day),latest_quote=max(days))
