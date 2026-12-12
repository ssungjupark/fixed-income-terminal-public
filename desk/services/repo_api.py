from datetime import date, timedelta
from decimal import Decimal as D, ROUND_DOWN
from uuid import UUID
from engine import repo, ledger
from services import portfolios as books
from services.db import connect

from services.repo_models import Contract, Replace, MarginEvent, Stress, Example

def desk(ident:UUID,day:date):
    with connect() as conn:
        p=books.book(conn,ident)
        events,masters=books.load(conn,ident,p['version'])
        state=ledger.project(events,masters,p['namespace'],day)
        lots=[dict(l,name=masters[l['version_id']]['name'],currency=masters[l['version_id']]['currency'])
              for l in state['lots'] if l['settle']<=day]
        return dict(portfolio=p,day=day,lots=lots,repos=state['repos'],balances=state['balances'])


def stress_book(ident,q):
    end=q.day+timedelta(days=q.horizon)
    with connect() as conn:
        p=books.book(conn,ident)
        events,masters=books.load(conn,ident,p['version'])
    # Only trades effective by the valuation date contribute contractual future flows.
    known=[dict(e,reversal_of=None) for e in ledger.active_events(events) if e['day']<=q.day]
    state=ledger.project(known,masters,p['namespace'],q.day)
    projected=ledger.project(known,masters,p['namespace'],end,validate_cash=False)
    cashflows=[(d,v,ref) for (d,ref,c,a),v in projected['postings'].items() if a=='cash' and c==q.currency]
    renewals=[]
    margins=[]
    unknown=False
    for r in state['repos']:
        t=r['terms']
        if r['closed'] or t['currency']!=q.currency:continue
        rows=[]
        for row in r['collateral']:
            c=masters[row['version_id']]['currency']
            same_day=r['value_day']==q.day
            rows.append(dict(row,dirty=q.marks.get(row['version_id'],row['dirty'] if same_day else None),
                             fx=1 if c==q.currency else q.fx.get(c,row['fx'] if same_day else None)))
        principal=D(t['principal'])
        measured=repo.margin(principal+repo.accrued(t,q.day),rows,r['cash_margin'],D(t['threshold']),D(t['mta']),
                             q.new_haircut,q.currency,q.price_pct,q.haircut_pp)
        maturity=date.fromisoformat(t['end'])
        days=(maturity-date.fromisoformat(t['day'])).days
        due=maturity+timedelta(days=days)
        rollover=D(0)
        if t['direction']=='borrow' and q.rollover_pct and maturity<=end:
            # New borrowing uses only this contract's returned, still-eligible securities.
            eligible=[v['effective'] for v,row in zip(measured['collateral'],rows) if masters[row['version_id']]['maturity']>due]
            if None in eligible:
                unknown=True
                rollover=None
            else:
                quantum=D(1) if q.currency=='KRW' and p['namespace']=='actual' else D('.01')
                rollover=min(principal*q.rollover_pct/100,sum(eligible,D(0))).quantize(quantum,rounding=ROUND_DOWN)
                cost=ledger.money(repo.interest(rollover,D(t['rate_pct'])+q.rate_bp/100,days,t['basis']),q.currency,p['namespace'])
                if rollover and rollover+cost<=0:raise ValueError('차환 시나리오 환매액 확인')
                renewals.append((maturity,rollover,due,rollover+cost,'RP/'+str(r['seq'])+'/roll'))
        margins.append(dict(seq=r['seq'],direction=t['direction'],end=maturity,pending=r['pending'],settled=r['cash_margin'],
                            maturity_interest=ledger.money(repo.accrued(t,maturity),q.currency,p['namespace']),
                            rollover=rollover,**measured))
    opening=q.opening if q.opening is not None else state['balances'].get(q.currency,{}).get('cash',D(0))
    funding=None if unknown else repo.ladder(q.day,end,opening,q.floor,cashflows,renewals)
    return dict(day=q.day,currency=q.currency,revision=p['version'],margins=margins,funding=funding,
                reason='차환 가능액 산출에 당일 담보 단가·환율 필요' if unknown else None)


def example(q:Example):
    cost=repo.interest(q.principal,q.rate_pct,q.days,q.basis)
    earned=repo.interest(q.asset_principal,q.asset_rate,q.days,q.basis)
    exposure=q.principal+cost
    if exposure<=0:raise ValueError('환매액은 양수여야 합니다')
    result=repo.margin(exposure,[dict(version_id=0,face=q.market,dirty=100,fx=1,haircut_pct=q.haircut_pct)],
                       D(0),q.threshold,q.mta,q.haircut_pct,'KRW')
    start=date(2024,1,1)
    end=start+timedelta(days=q.days)
    rounded=ledger.money(exposure,'KRW','actual')
    cases=[]
    for pct in (0,50,100):
        amount=ledger.money(q.principal*pct/100,'KRW','actual')
        cash=repo.ladder(end-timedelta(days=1),end,q.opening,D(0),[(end,-rounded,'T07')],
                         [(end,amount,end+timedelta(days=q.days),amount,'T13')])
        cases.append(dict(pct=pct,**cash['rows'][0]))
    return dict(namespace='synthetic',interest=cost,asset_income=earned,net_income=earned-cost,
                              redemption=rounded,cases=cases,**result)
