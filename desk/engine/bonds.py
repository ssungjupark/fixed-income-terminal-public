"""Versioned, deterministic research prices. A price is quoted per 100 of face."""
from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from math import fsum, isfinite

VERSION = 'bond-research-1'
BP = 0.0001
PROFILES = {
    'GEN_PERIODIC': ('30E/360 European', 'periodic'),
    'KTB_ISSUE_MODEL': ('Actual/Actual regular coupon period', 'first_simple'),
    'US_REGULAR_RESEARCH': ('Actual/Actual regular coupon period', 'periodic'),
    'ZERO_PERIODIC': ('30E/360 European', 'periodic'),
    'BANK_DISCOUNT': ('ACT/360', 'bank_discount'),
    'SIMPLE_INVESTMENT': ('ACT/360', 'simple_investment'),
}

@dataclass(frozen=True)
class Terms:
    issue: date
    accrual: date
    maturity: date
    coupon: float
    frequency: int
    profile: str
    currency: str

def shift_month(anchor, months, eom):
    index=anchor.year*12+anchor.month-1+months
    year, month=divmod(index,12)
    last=monthrange(year,month+1)[1]
    return date(year,month+1,last if eom else min(anchor.day,last))

def icma_fraction(start,end,reference_end,frequency,eom=False):
    """Split stubs across notional regular periods anchored to a known coupon date."""
    if end<start or frequency not in (1,2,4,12):raise ValueError('ICMA_REFERENCE_PERIOD')
    step=12//frequency
    index=((start.year-reference_end.year)*12+start.month-reference_end.month)//step
    def boundary(i):return shift_month(reference_end,i*step,eom)
    while boundary(index)>start:index-=1
    total=0.
    while boundary(index)<end:
        left,right=boundary(index),boundary(index+1)
        overlap=(min(end,right)-max(start,left)).days
        total+=max(0,overlap)/(right-left).days/frequency
        index+=1
    return total

def days_30e(start,end):
    return 360*(end.year-start.year)+30*(end.month-start.month)+min(end.day,30)-min(start.day,30)

def cashflows(t,settle):
    if t.profile not in PROFILES:
        raise ValueError('UNSUPPORTED_PROFILE · 발행조건 또는 지급 관행을 확인하세요')
    if not t.accrual<=settle<t.maturity or settle<t.issue:
        raise ValueError('SETTLEMENT_OUTSIDE_TERM · 발행일 이후, 만기 전 결제일이 필요합니다')
    if t.frequency not in (1,2,4,12) or t.coupon<0 or not isfinite(t.coupon):
        raise ValueError('INVALID_TERMS')
    if t.profile in ('ZERO_PERIODIC','BANK_DISCOUNT','SIMPLE_INVESTMENT'):
        if t.frequency!=1 or t.coupon!=0:raise ValueError('ZERO_COUPON_TERMS_REQUIRED')
        years=days_30e(settle,t.maturity)/360 if t.profile=='ZERO_PERIODIC' else (t.maturity-settle).days/360
        return [dict(start=t.accrual,end=t.maturity,payment=t.maturity,coupon=0.,principal=100.,years=years)],0.
    step=12//t.frequency
    is_end=lambda d:d.day==monthrange(d.year,d.month)[1]
    eom=is_end(t.accrual) and is_end(t.maturity)
    # Generate from the original maturity anchor, avoiding month-end drift.
    dates=[t.maturity]
    for i in range(1,1201):
        prev=shift_month(t.maturity,-i*step,eom)
        dates.append(prev)
        if prev<=t.accrual:break
    if dates[-1]!=t.accrual:
        raise ValueError('IRREGULAR_PERIOD_UNSUPPORTED · 비정규 지급일정')
    dates.reverse()
    amounts=[]
    coupon=100*t.coupon/t.frequency
    for start,end in zip(dates,dates[1:]):
        if end<=settle:continue  # Exclude cash flows on settlement.
        if not amounts:
            if PROFILES[t.profile][0].startswith('30E'):
                elapsed=days_30e(start,settle)/days_30e(start,end)
            else:
                elapsed=icma_fraction(start,settle,t.maturity,t.frequency,eom)*t.frequency
            accrued=coupon*elapsed
            first=1-elapsed
        amounts.append(dict(start=start,end=end,payment=end,coupon=coupon,
                            principal=100. if end==t.maturity else 0.,
                            years=(first+len(amounts))/t.frequency))
    return amounts,accrued

def discounted(flows, frequency, kind, y):
    """Return each PV and its first two log derivatives against nominal yield."""
    b=1+y/frequency
    if kind in ('periodic','first_simple') and b<=0:raise ValueError('YIELD_DOMAIN')
    output=[]
    first=flows[0]['years']
    for n,cf in enumerate(flows):
        years=cf['years']
        if kind=='periodic':
            df=b**(-years*frequency)
            slope=-years/b
            curvature=years/(frequency*b*b)
        elif kind=='bank_discount':
            df=1-y*years
            if df<=0:raise ValueError('DISCOUNT_DOMAIN')
            slope=-years/df
            curvature=-slope*slope
        else:
            simple=years if kind=='simple_investment' else first
            denominator=1+y*simple
            if denominator<=0:raise ValueError('YIELD_DOMAIN')
            power=n if kind=='first_simple' else 0
            df=(b**(-power) if power else 1.)/denominator
            slope=-simple/denominator
            curvature=(simple/denominator)**2
            if power:
                slope-=power/(frequency*b)
                curvature+=power/(frequency*b)**2
        output.append(((cf['coupon']+cf['principal'])*df,slope,curvature,df))
    return output

def evaluate(terms, settlement, input_kind, value, face=100., shock_bp=100.):
    if not all(isfinite(x) for x in (value,face,shock_bp)):raise ValueError('NONFINITE_INPUT')
    flows,ai=cashflows(terms,settlement)
    day_count,kind=PROFILES[terms.profile]
    def price(rate):
        return fsum(p for p,_,_,_ in discounted(flows,terms.frequency,kind,rate))
    if input_kind=='yield_pct':
        y=value/100
    elif input_kind in ('clean','dirty'):
        if not any(cf['years']>0 and cf['coupon']+cf['principal']>0 for cf in flows):
            raise ValueError('ZERO_YIELD_PERIOD · 역산할 할인기간이 없습니다')
        target=value+(ai if input_kind=='clean' else 0)
        if target<=0:raise ValueError('PRICE_NONPOSITIVE')
        if kind in ('bank_discount','simple_investment'):
            years=flows[0]['years']
            y=((1-target/100) if kind=='bank_discount' else (100/target-1))/years
        else:
            # Strictly decreasing positive cash flows guarantee a unique root.
            lo,hi=-terms.frequency,1.
            for _ in range(100):
                if price(hi)<=target:break
                hi*=2
            else:raise ValueError('YIELD_NOT_BRACKETED')
            for _ in range(150):
                mid=(lo+hi)/2
                if mid<=-terms.frequency:raise ValueError('YIELD_RESOLUTION_LIMIT')
                try:pv=price(mid)
                except OverflowError:pv=float('inf')
                if pv>target:lo=mid
                else:hi=mid
            y=(lo+hi)/2
        if abs(price(y)-target)>1e-8:raise ValueError('PRICE_RESIDUAL')
    else:raise ValueError('PRICE_KIND_REQUIRED')
    try:
        parts=discounted(flows,terms.frequency,kind,y)
        dirty=fsum(p for p,_,_,_ in parts)
        if dirty<=0 or not isfinite(dirty):raise ValueError('PRICE_RANGE')
        mac=fsum(cf['years']*p for cf,(p,_,_,_) in zip(flows,parts))/dirty
        mod=-fsum(p*slope for p,slope,_,_ in parts)/dirty
        convexity=fsum(p*(slope*slope+curve) for p,slope,curve,_ in parts)/dirty
        up,down=price(y+BP),price(y-BP)
        shocked=price(y+shock_bp*BP)
    except (OverflowError,ZeroDivisionError):
        raise ValueError('PRICE_RANGE') from None
    clean=dirty-ai
    return dict(model_version=VERSION,profile=terms.profile,day_count=day_count,
                compounding=kind,frequency=terms.frequency,settlement=settlement,face=face,
                currency=terms.currency,quote_basis=100,calendar='NullCalendar / Unadjusted v1',
                entitlement='결제일 지급 제외 · 별도 권리락 없음',purpose='세전 연구 시나리오',
                ytm_pct=y*100,clean=clean,dirty=dirty,accrued=ai,
                current_yield_pct=10000*terms.coupon/clean if clean>0 else None,
                macaulay=mac,modified=mod,convexity=convexity,bump_bp=1,
                dv01_per100=(down-up)/2,dv01_position=(down-up)/2*face/100,
                position_value=dirty*face/100,pnl_up_1bp=(up-dirty)*face/100,
                shock_bp=shock_bp,shocked_dirty=shocked,shock_pnl=(shocked-dirty)*face/100,
                flows=[dict(cf,pv=p,discount_factor=df,amount=cf['coupon']+cf['principal']) for cf,(p,_,_,df) in zip(flows,parts)])

def treasury_short_coupon(face,coupon_rate,actual_days,reference_days):
    """31 CFR 356 Appendix B. Daily interest decimal dollars per USD 1,000."""
    if not 0<actual_days<=reference_days or face<=0:raise ValueError('INVALID_SHORT_PERIOD')
    daily=(Decimal(1000)*coupon_rate/(2*reference_days)).quantize(Decimal('.000000001'),rounding=ROUND_HALF_UP)
    return (daily*actual_days*face/1000).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
