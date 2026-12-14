"""Local private books, serialized commands, immutable daily closes."""
from datetime import date,datetime,timezone
from decimal import Decimal
from hashlib import sha256
import json
from uuid import uuid4
from services.db import Jsonb
from engine import ledger,repo
from engine.bonds import evaluate
from services.db import connect
from services import bonds
from services.portfolio_models import Book, Cash, Trade, Reserve, Reversal, Closing

D=Decimal
ZERO=D(0)
MODEL='portfolio-2-rp'
Conflict=ledger.Conflict


def plain(obj):
    return json.loads(json.dumps(obj,default=str,allow_nan=False))


def digest(obj):
    return sha256(json.dumps(plain(obj),sort_keys=True,separators=(',',':')).encode()).hexdigest()


def book(conn,ident,lock=False):
    row=conn.execute("SELECT * FROM portfolio WHERE id=? AND owner_name='local'",(ident,)).fetchone()
    if not row:raise LookupError()
    return row


def create(data):
    with connect() as conn:
        return conn.execute('INSERT INTO portfolio(id,name,base_ccy,namespace) VALUES(?,?,?,?) RETURNING *',
                            (uuid4(),data.name,data.base_ccy,data.namespace)).fetchone()


def list_books():
    with connect() as conn:return conn.execute("SELECT * FROM portfolio WHERE owner_name='local' ORDER BY created_at DESC").fetchall()


def load(conn,ident,version=None):
    events=conn.execute('SELECT * FROM portfolio_event WHERE portfolio_id=? AND (? IS NULL OR seq<=?) ORDER BY seq',
                        (ident,version,version)).fetchall()
    ids=list({e['term_version'] for e in events if e['term_version']})
    ids=set(ids)
    ids.update(r['version_id'] for e in events for r in e['body'].get('collateral',[]))
    rows=conn.execute('SELECT b.* '+bonds.READ+' WHERE version_id IN (SELECT value FROM json_each(?))',(Jsonb(list(ids)),)).fetchall()
    masters={r['version_id']:r for r in rows}
    if len(masters)!=len(ids):raise PermissionError()
    return events,masters


def journals(state):
    return [dict(day=d,ref=ref,currency=ccy,account=a,amount=v)
            for (d,ref,ccy,a),v in sorted(state['postings'].items()) if v]


def submit(ident,key,kind,data,target=None,preview=False):
    if not preview and (not key or len(key)>160):raise ValueError('Idempotency-Key가 필요합니다')
    body=data.model_dump(mode='json')
    with connect() as conn:
        p=book(conn,ident,True)
        events,masters=load(conn,ident)
        prior=next((e for e in events if e['event_key']==key),None)
        if prior:
            original={k:v for k,v in prior['body'].items() if k in body}
            if prior['kind']!=kind or prior['reversal_of']!=target or original!=body:raise Conflict('같은 티켓 키로 다른 요청을 보냈습니다')
            return dict(seq=prior['seq'],portfolio_id=ident,version=prior['seq'])
        term_version=None
        day=getattr(data,'day',None)
        if kind in ('reverse','amend'):
            old=next((e for e in events if e['seq']==target),None)
            if not old:raise LookupError()
            if old['kind']=='reverse' or any(e['reversal_of']==target for e in events):raise Conflict('이미 취소되었거나 반대 전표입니다')
            if kind=='reverse':day=old['day']
            elif old['kind'] not in ('trade','amend'):raise ValueError('거래만 정정할 수 있습니다')
        if kind in ('trade','amend','reserve'):
            row=bonds.detail(data.bond_id,data.version_id)
            if p['namespace']!=row['namespace']:raise ValueError('장부와 종목의 자료 구분 불일치')
            if not row['issue']<=day<row['maturity'] or day<row['accrual']:raise ValueError('거래일이 종목 기간 밖입니다')
            if kind in ('trade','amend') and data.settle>=row['maturity']:raise ValueError('만기 이전 결제만 지원합니다')
            if kind=='reserve' and not day<data.release<=row['maturity']:raise ValueError('담보 해제일 범위 오류')
            body['currency']=row['currency']
            term_version=data.version_id
            masters[term_version]=row
        elif kind in ('repo','repo_replace'):
            if data.snapshot_id:
                snap=conn.execute('SELECT as_of,namespace FROM snapshot WHERE id=?',(data.snapshot_id,)).fetchone()
                if not snap or snap['as_of']!=day or snap['namespace']!=p['namespace']:
                    raise ValueError('담보 평가 기준일과 장부 구분에 해당하는 스냅숏이 필요합니다')
            versions=list({r.version_id for r in data.collateral})
            rows=conn.execute('SELECT b.* '+bonds.READ+' WHERE version_id IN (SELECT value FROM json_each(?))',(Jsonb(versions),)).fetchall()
            if len(rows)!=len(versions) or any(r['namespace']!=p['namespace'] for r in rows):
                raise ValueError('장부의 자료 구분 및 담보 종목 버전을 확인하세요')
            masters.update({r['version_id']:r for r in rows})
        elif kind=='cash' and ledger.money(data.amount,data.currency,p['namespace'])!=data.amount:
            raise ValueError('통화 현금단위 확인 · 실제 KRW 1원, USD 및 검산 0.01')
        seq=p['version']+1
        new=dict(seq=seq,kind=kind,day=day,body=body,term_version=term_version,reversal_of=target)
        # Project through maturity so a backdated change cannot invalidate a later sale or settlement.
        original=ledger.project(events,masters,p['namespace'],date.max)['postings']
        updated=ledger.project([*events,new],masters,p['namespace'],date.max)['postings']
        if preview and kind=='repo':
            cost=ledger.money(repo.accrued(body,data.end),data.currency,p['namespace'])
            net=None if data.asset_rate is None else repo.interest(data.asset_principal,data.asset_rate,(data.end-data.day).days,data.basis)-repo.accrued(body,data.end)
            return dict(interest=cost,net_income=net,redemption=data.principal+cost,opening_cash=data.principal*(1 if data.direction=='borrow' else -1))
        if preview:
            preview_state=ledger.project([*events,new],masters,p['namespace'],data.settle)
            return dict(currency=body['currency'],settle=data.settle,
                        cash_change=updated.get((data.settle,str(seq)+'/settle',body['currency'],'cash'),ZERO),
                        fee=ledger.money(data.fee,body['currency'],p['namespace']),positions=preview_state['positions'])
        conn.execute('INSERT INTO portfolio_event(portfolio_id,seq,event_key,kind,day,term_version,body,reversal_of) VALUES(?,?,?,?,?,?,?,?)',
                     (ident,seq,key,kind,day,term_version,Jsonb(body),target))
        deltas=[]
        for entry in sorted(original.keys()|updated.keys()):
            difference=updated.get(entry,ZERO)-original.get(entry,ZERO)
            if difference:deltas.append((ident,seq,len(deltas)+1,*entry,difference))
        if deltas:
            conn.executemany('INSERT INTO portfolio_posting VALUES(?,?,?,?,?,?,?,?)',deltas)
        conn.execute('UPDATE portfolio SET version=? WHERE id=?',(seq,ident))
        return dict(seq=seq,portfolio_id=ident,version=seq)


def detail(ident,day,version=None):
    with connect() as conn:
        p=book(conn,ident)
        rev=p['version'] if version is None else version
        if not 0<=rev<=p['version']:raise ValueError('장부 버전 범위 오류')
        events,masters=load(conn,ident,rev)
        state=ledger.project(events,masters,p['namespace'],day)
        history=conn.execute('SELECT id,day,revision,created_at FROM portfolio_close WHERE portfolio_id=? ORDER BY day DESC,created_at DESC LIMIT 120',(ident,)).fetchall()
        known=[e for e in ledger.active_events(events) if e['day']<=day]
        projected=ledger.project([dict(e,reversal_of=None) for e in known],masters,p['namespace'],date.max,validate_cash=False)
        future=[dict(day=d,ref=ref,currency=c,amount=v) for (d,ref,c,a),v in sorted(projected['postings'].items())
                if a=='cash' and d>day and v]
        return dict(portfolio=p,day=day,revision=rev,events=events,journal=journals(state),cash_schedule=future,
                    repos=state['repos'],positions=state['positions'],lots=state['lots'],matches=state['matches'],balances=state['balances'],closes=history)


def curve_context(request,p):
    if not request.curve_id and not request.scenario_id:return None
    from services import curves
    shock=curves.read('scenario',request.scenario_id) if request.scenario_id else None
    curve_id=request.curve_id or shock['curve_id']
    if shock and shock['curve_id']!=curve_id:raise ValueError('시나리오의 기준 커브 불일치')
    sel,day,_,snap=curves.baseline(curve_id)
    namespace='synthetic' if sel.market=='T06' else 'actual'
    if p['namespace']!=namespace or request.day!=day:raise ValueError('장부 구분 또는 마감일이 커브와 다릅니다')
    if request.snapshot_id and (not snap or snap['id']!=request.snapshot_id):raise ValueError('스냅숏과 커브 불일치')
    return dict(id=curve_id,market=sel.market,currency='USD' if sel.market=='US' else 'KRW',snapshot_id=snap['id'] if snap else None)


def check_snapshot(conn,request,p):
    if request.snapshot_id:
        snap=conn.execute('SELECT * FROM snapshot WHERE id=?',(request.snapshot_id,)).fetchone()
        if not snap:raise LookupError()
        if snap['namespace']!=p['namespace'] or snap['as_of']<request.day:raise ValueError('평가 스냅숏 범위가 다릅니다')


def value_position(pos,row,request,mark,context,namespace):
    face=pos['face']
    ccy=pos['currency']
    out=dict(pos,rating='미등급/미확보',value=None,unrealized=None,holding_ai=None,dv01=None,stress=None,
             price_source=None,modified=None,kr01=[],reason=None)
    if not face:
        return dict(out,value=ZERO,unrealized=ZERO,holding_ai=ZERO,dv01=ZERO,stress=ZERO)
    if mark and mark.day!=request.day:return dict(out,reason='평가가 기준일 불일치')
    _,accrued=ledger.cashflows(ledger.terms(row),request.day)
    ai=mark.ai if mark else D(str(accrued))
    dirty=mark.price+(ai if mark.basis=='clean' else ZERO) if mark else None
    out['price_source']=mark.reference if mark else None
    if context and ccy==context['currency']:
        try:
            from services import curves
            risk=curves.compare(curves.Compare(curve_id=context['id'],scenario_id=request.scenario_id,
                                settlement=request.day,bond_id=row['bond_id'],version_id=row['version_id'],
                                dirty=float(dirty) if dirty is not None else None))['risk']
            if dirty is None:
                dirty=D(str(risk['base']))
                out['price_source']='ECOS 국고채 표준채 모형 v1' if context['market']=='KTB' else '승인 커브 연구가격'
            out['stress']=D(str(risk['pnl']))*face/100
            out['kr01']=[dict(years=k['years'],amount=D(str(k['kr01']))*face/100) for k in risk['keys']]
        except ValueError as exc:
            out['reason']='커브 평가 보류 · '+str(exc)
    if dirty is None:return dict(out,reason=out['reason'] or '당일 평가가 미확보')
    value=ledger.money(dirty*face/100,ccy,namespace)
    clean_value=ledger.money((dirty-ai)*face/100,ccy,namespace)
    try:
        analytics=evaluate(ledger.terms(row),request.day,'dirty',float(dirty),float(face))
        out.update(modified=analytics['modified'],dv01=D(str(analytics['dv01_position'])))
    except ValueError:
        out['reason']='YTM 위험 계산 보류'
    return dict(out,value=value,dirty=dirty,clean=dirty-ai,unrealized=clean_value-pos['cost'],holding_ai=value-clean_value)


def sum_complete(values):
    values=list(values)
    return None if any(x is None for x in values) else sum(values,ZERO)


def valuation(state,masters,request,p,context):
    marks={m.version_id:m for m in request.marks}
    if any(v not in {x['version_id'] for x in state['positions']} for v in marks):raise ValueError('미보유 종목의 평가가')
    positions=[value_position(pos,masters[pos['version_id']],request,marks.get(pos['version_id']),context,p['namespace'])
               for pos in state['positions']]
    fx={r.currency:r.rate for r in request.fx if r.day==request.day}
    fx[p['base_ccy']]=D(1)
    totals={}
    for ccy in sorted({p['base_ccy'],*state['balances'],*(v['currency'] for v in positions)}):
        a=state['balances'].get(ccy,{})
        rows=[v for v in positions if v['currency']==ccy]
        def field(name):return sum_complete(r[name] for r in rows)
        assets=field('value')
        cash=a.get('cash',ZERO)
        due=a.get('receivable',ZERO)+a.get('coupon_due',ZERO)
        owed=-a.get('payable',ZERO)
        repo_accrued=sum((ledger.money(repo.accrued(r['terms'],request.day),ccy,p['namespace'])*
                          (-1 if r['terms']['direction']=='borrow' else 1) for r in state['repos']
                          if not r['closed'] and r['terms']['currency']==ccy),ZERO)
        financing=sum((a.get(k,ZERO) for k in ('repo_debt','repo_loan','repo_margin')),repo_accrued)
        nav=sum_complete([assets,cash,due,-owed,financing])
        pnl=sum_complete([-a.get('realized',ZERO),field('unrealized'),-a.get('interest',ZERO),field('holding_ai'),repo_accrued,-a.get('fees',ZERO)])
        capital=-a.get('capital',ZERO)
        duration_value=sum_complete(D(str(v['modified']))*v['value'] if v['modified'] is not None and v['value'] is not None else (ZERO if not v['face'] else None) for v in rows)
        if nav is not None and nav!=capital+pnl:raise ArithmeticError('NAV 원장 대사 불일치')
        totals[ccy]=dict(cash=cash,receivable=due,payable=owed,assets=assets,nav=nav,capital=capital,
                         bond_duration=duration_value/assets if duration_value is not None and assets else None,
                         nav_duration=duration_value/nav if duration_value is not None and nav else None,
                         fees=a.get('fees',ZERO),realized=-a.get('realized',ZERO),unrealized=field('unrealized'),
                         repo_debt=-a.get('repo_debt',ZERO),repo_loan=a.get('repo_loan',ZERO),repo_margin=a.get('repo_margin',ZERO),repo_accrued=repo_accrued,
                         interest=sum_complete([-a.get('interest',ZERO),field('holding_ai'),repo_accrued]),pnl=pnl,dv01=field('dv01'),
                         stress=field('stress') if request.scenario_id else None,fx=fx.get(ccy),
                         reconciliation=None if nav is None else nav-capital-pnl)
    def convert(value,ccy):
        if value==0:return ZERO
        return value*fx[ccy] if value is not None and ccy in fx else None
    nav=sum_complete(convert(t['nav'],c) for c,t in totals.items())
    external=sum_complete(convert(f['amount'],f['currency']) for f in state['flows'] if f['day']==request.day)
    known=[r for r in positions if r['face']]
    grouped={}
    for row in known:
        years=(row['maturity']-request.day).days/365.25
        bucket='≤1Y' if years<=1 else '1–3Y' if years<=3 else '3–5Y' if years<=5 else '5–10Y' if years<=10 else '>10Y'
        key=(row['currency'],bucket,row['rating'])
        grouped.setdefault(key,[]).append(row)
    exposures=[dict(currency=c,maturity=b,rating=g,face=sum(v['face'] for v in group),
                    value=sum_complete(v['value'] for v in group)) for (c,b,g),group in grouped.items()]
    return dict(status='complete' if nav is not None else 'partial',nav=nav,external_today=external,
                totals=totals,positions=positions,exposures=exposures,coverage=dict(held=len(known),priced=sum(r['value'] is not None for r in known)),
                matches=state['matches'],journal=journals(state),model=MODEL,curve_id=context['id'] if context else None,
                snapshot_id=request.snapshot_id or (context or {}).get('snapshot_id'),scenario_id=request.scenario_id)


def close(ident,request):
    with connect() as conn:
        p=book(conn,ident,True)
        events,masters=load(conn,ident)
        check_snapshot(conn,request,p)
        context=curve_context(request,p)
        prev=conn.execute('SELECT * FROM portfolio_close WHERE portfolio_id=? AND day<? ORDER BY day DESC, created_at DESC,rowid DESC LIMIT 1',
                          (ident,request.day)).fetchone()
        inputs=request.model_dump(mode='json')
        prev_id=prev['id'] if prev else None
        stale=False
        if prev:
            history=conn.execute('''SELECT id,day,previous_id FROM (SELECT *,row_number() over(partition by day order by created_at desc,rowid desc) AS rank FROM portfolio_close
                WHERE portfolio_id=? AND day<?) WHERE rank=1 ORDER BY day''',(ident,request.day)).fetchall()
            prior_id=None
            for entry in history:
                if entry['previous_id']!=prior_id:
                    stale=True
                    break
                prior_id=entry['id']
            event_dates={e['seq']:e['day'] for e in events}
            stale=stale or any(e['seq']>prev['revision'] and
                min(e['day'],event_dates.get(e['reversal_of'],e['day']))<=prev['day'] for e in events)
        # Repricing an ancestor can invalidate returns without changing the direct predecessor.
        key=digest([str(ident),p['version'],MODEL,inputs,prev_id,stale])
        cached=conn.execute('SELECT facts FROM portfolio_close WHERE id=?',(key,)).fetchone()
        if cached:return cached['facts']
        state=ledger.project(events,masters,p['namespace'],request.day)
        result=valuation(state,masters,request,p,context)
        result.update(id=key,day=request.day,base_ccy=p['base_ccy'],revision=p['version'],previous_id=prev_id,
                      attribution=None,period_pnl=None,period_return_pct=None,twr_pct=None,excess_pp=None,benchmark_return_pct=None,
                      benchmark_base=None,cumulative_excess_pp=None,performance_reason='첫 마감',benchmark=request.benchmark.model_dump(mode='json') if request.benchmark else None)
        if prev:
            previous=prev['facts']
            gap=any(prev['day']<f['day']<request.day for f in state['flows'])
            if stale or gap or result['external_today'] is None:
                result['performance_reason']='이전 마감 재작성 또는 외부흐름일 마감 필요'
            else:
                old=D(previous['nav']) if previous['nav'] is not None else None
                pnl,r=ledger.performance(result['nav'],old,result['external_today'])
                result.update(period_pnl=pnl,period_return_pct=r*100 if r is not None else None,
                              performance_reason='평가 또는 양수 기초 NAV 필요' if r is None else '외부흐름은 장 마감 후 반영')
                if pnl is not None:
                    components={k:ZERO for k in ('realized','unrealized','interest','fees','fx')}
                    complete=True
                    for c in result['totals'].keys()|previous['totals'].keys():
                        current=result['totals'].get(c,{})
                        earlier=previous['totals'].get(c,{})
                        end_fx=current.get('fx')
                        start_fx=earlier.get('fx')
                        if end_fx is None or (earlier.get('nav') is not None and D(earlier['nav']) and start_fx is None):
                            complete=False
                            break
                        for k in ('realized','unrealized','interest','fees'):
                            components[k]+=(D(current.get(k,0))-D(earlier.get(k,0)))*end_fx*(-1 if k=='fees' else 1)
                        if start_fx is not None:components['fx']+=D(earlier['nav'])*(end_fx-D(start_fx))
                    if complete:
                        components['residual']=pnl-sum(components.values(),ZERO)
                        result['attribution']=components
                prior=previous['twr_pct']
                if r is not None and prior is not None:result['twr_pct']=((1+D(prior)/100)*(1+r)-1)*100
                b=request.benchmark
                last=previous.get('benchmark')
                if (r is not None and b and last and b.day==request.day and last['day']==str(prev['day'])
                        and b.name==last['name'] and b.currency==last['currency']==p['base_ccy']
                        and b.basis==last['basis']=='total_return'):
                    br=b.level/D(last['level'])-1
                    result.update(benchmark_return_pct=br*100,excess_pp=(r-br)*100)
                    start=previous.get('benchmark_base')
                    if start and result['twr_pct'] is not None:
                        result.update(benchmark_base=start,cumulative_excess_pp=result['twr_pct']-(b.level/D(start)-1)*100)
        elif result['nav'] is not None and result['nav']>0:result['twr_pct']=ZERO
        b=request.benchmark
        if not prev and b and b.day==request.day and b.currency==p['base_ccy'] and b.basis=='total_return':
            result['benchmark_base']=b.level
        facts=plain(result)
        conn.execute('INSERT INTO portfolio_close(id,portfolio_id,day,revision,previous_id,inputs,facts) VALUES(?,?,?,?,?,?,?)',
                     (key,ident,request.day,p['version'],prev_id,Jsonb(inputs),Jsonb(facts)))
        return facts


def reports(key=None):
    query = """SELECT c.id, c.day, c.revision, p.name, p.namespace, p.id AS portfolio_id,
                      json_extract(c.facts, '$.status') AS status
               FROM portfolio_close c JOIN portfolio p ON p.id=c.portfolio_id
               WHERE p.owner_name='local'"""
    with connect() as conn:
        if key is None:
            return conn.execute(query + ' ORDER BY c.day DESC,c.created_at DESC,c.rowid DESC').fetchall()
        row = conn.execute("""SELECT p.name,p.namespace,p.id AS portfolio_id,c.facts
                              FROM portfolio_close c JOIN portfolio p ON p.id=c.portfolio_id
                              WHERE p.owner_name='local' AND c.id=?""", (key,)).fetchone()
        if not row:
            raise LookupError('이 브라우저에서 해당 일마감을 찾을 수 없습니다.')
        return row


def read_close(key):
    with connect() as conn:
        row=conn.execute('SELECT * FROM portfolio_close WHERE id=?',(key,)).fetchone()
        if not row:raise LookupError()
        p=book(conn,row['portfolio_id'])
        load(conn,p['id'],row['revision'])
        request=Closing(**row['inputs'])
        curve_context(request,p)
        return row['facts']
