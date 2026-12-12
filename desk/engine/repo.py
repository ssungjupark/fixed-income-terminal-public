"""Fixed-rate classic repo, haircut margin and a single refinancing scenario."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING

D = Decimal
ZERO = D(0)
HUNDRED = D(100)


def interest(principal, pct, days, basis):
    return D(principal) * D(pct) * days / (HUNDRED * (365 if basis == 'ACT/365F' else 360))


def accrued(contract, day):
    start = date.fromisoformat(contract['day'])
    end = date.fromisoformat(contract['end'])
    return interest(contract['principal'], contract['rate_pct'], (min(day, end) - start).days, contract['basis'])


def margin(exposure, collateral, cash, threshold, mta, new_haircut, currency, price_pct=ZERO, haircut_pp=ZERO):
    values = []
    for row in collateral:
        haircut = D(row['haircut_pct']) + haircut_pp
        if not ZERO <= haircut < HUNDRED:
            raise ValueError('충격 적용 후 헤어컷은 0 이상 100% 미만이어야 합니다')
        dirty, fx = row.get('dirty'), row.get('fx')
        market = None if dirty is None or fx is None else D(row['face'])*D(dirty)*D(fx)*(1+price_pct/HUNDRED)/HUNDRED
        values.append(dict(version_id=row['version_id'], market=market, effective=None if market is None else market*(1-haircut/HUNDRED)))
    effective = None if any(v['effective'] is None for v in values) else cash+sum((v['effective'] for v in values),ZERO)
    gap = None if effective is None else max(ZERO,exposure-effective)
    call = None if gap is None else max(ZERO,gap-threshold)
    if call is not None and call < mta:
        call = ZERO
    unit = D(1) if currency=='KRW' else D('.01')
    extra = None if gap is None else (gap/(1-new_haircut/HUNDRED)).quantize(unit,rounding=ROUND_CEILING)
    return dict(exposure=exposure,collateral=values,effective=effective,shortfall=gap,call=call,additional_market=extra)


def ladder(start, end, opening, floor, cashflows, renewals):
    """Confirmed cash flows and scenario flows in exactly one currency."""
    buckets=defaultdict(lambda:dict(inflow=ZERO,outflow=ZERO,rollover=ZERO,roll_repayment=ZERO,refs=[]))
    for dt,amount,ref in cashflows:
        if start < dt <= end:
            row=buckets[dt]
            row['inflow' if amount>=0 else 'outflow']+=abs(amount)
            row['refs'].append(ref)
    for dt,principal,due,redemption,ref in renewals:
        if start < dt <= end:
            buckets[dt]['rollover']+=principal
            buckets[dt]['refs'].append(ref)
        if start < due <= end:
            buckets[due]['roll_repayment']+=redemption
    balance=opening
    first=start if opening<floor else None
    rows=[]
    for offset in range(1,(end-start).days+1):
        day=start+timedelta(days=offset)
        row=buckets[day]
        before=balance
        balance+=row['inflow']-row['outflow']+row['rollover']-row['roll_repayment']
        shortage=max(ZERO,floor-balance)
        if shortage and first is None:
            first=day
        rows.append(dict(day=day,opening=before,**row,closing=balance,shortage=shortage))
    return dict(first_shortage=first,opening=opening,rows=rows)
