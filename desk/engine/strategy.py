"""Horizon decomposition and long-only model portfolios, per 100 invested."""
from calendar import monthrange
from datetime import timedelta
from math import fsum, exp
from scipy.optimize import brentq
from engine.bonds import shift_month
from engine.curves import pv, risk
from engine.market import business_gap


def years(start,end):
    """ACT/ACT ISDA across calendar years for funding and synthetic zero instruments."""
    total=0.
    while start<end:
        next_year=start.replace(year=start.year+1,month=1,day=1)
        stop=min(end,next_year)
        total+=(stop-start).days/(366 if monthrange(start.year,2)[1]==29 else 365)
        start=stop
    return total


def carry(curve,flows,h,remaining,realized,fixed_end,funding_pct,reinvest_pct,cost,
          nodes=(),spread=0.,spread_shock=0.,funding_principal=None):
    base=pv(curve,flows,spread_bp=spread)
    receipts=fsum(amount*(1+reinvest_pct/100*age) for age,amount in realized)
    fixed=fixed_end
    unchanged=pv(curve,remaining,spread_bp=spread)
    stressed=pv(curve,remaining,nodes,spread+spread_shock)
    financing=(base if funding_principal is None else funding_principal)*funding_pct/100*h
    carry_pnl=fixed+receipts-base
    roll=unchanged-fixed
    total=stressed+receipts-base-financing-cost
    target=base+financing+cost-receipts
    breakeven=None
    if remaining and target>0:
        def terminal_yield(price):
            return brentq(lambda y:fsum(a*exp(-t*y) for t,a in remaining)-price,-10,100)
        from math import expm1
        be=expm1(terminal_yield(target))
        baseline=expm1(terminal_yield(unchanged))
        breakeven=dict(yield_pct=100*be,move_bp=(be-baseline)*10000)
    return dict(base=base,receipts=receipts,fixed_end=fixed,unchanged_end=unchanged,
                scenario_end=stressed,carry=carry_pnl,roll=roll,shock=stressed-unchanged,
                funding=financing,cost=cost,pnl=total,return_pct=100*total/base,breakeven=breakeven)


def zero_carry(curve,t,h,funding,reinvest,cost,nodes=(),spread=0.,spread_shock=0.,funding_principal=None):
    base=pv(curve,[(t,100)],spread_bp=spread)
    left=max(0.,t-h)
    return carry(curve,[(t,100)],h,[(left,100)] if left else [],
                 [] if left else [(h-t,100)],100*(base/100)**(left/t) if left else 0.,
                 funding,reinvest,cost,nodes,spread,spread_shock,funding_principal)


def weights(kind,short,target,long):
    if not 0<short< long or not short<=target<=long:
        raise ValueError('롱온리 목표 듀레이션이 단기·장기 구간을 벗어났습니다')
    if kind=='bullet':return [(target,1.)]
    weight=(long-target)/(long-short)
    if kind=='barbell':return [(short,weight),(long,1-weight)]
    # Equal market-value rungs centred on target duration.
    width=min(target-short,long-target)
    if width==0:return [(target,1.)]
    return [(target+width*i/2,.2) for i in range(-2,3)]


def backtest(daily,kind,short,target,long,fee_bp,market="US"):
    """Month-end signal, following market business day's close execution on research zero prices."""
    allocation=weights(kind,short,target,long)
    cash=100.
    holdings=[]
    peak=100.
    drawdown=fees=buys=sells=0.
    series=[]
    prior=None
    trades=[]
    gaps=[]
    for day,curve in sorted(daily.items()):
        # Settle each matured lot once before marking or allocating cash.
        matured=any(maturity<=day for maturity,_ in holdings)
        active=[]
        for maturity,face in holdings:
            if maturity<=day:cash+=face
            else:active.append((maturity,face))
        holdings=active
        def mark():
            return fsum(face*curve.df(years(day,maturity)) for maturity,face in holdings)
        before=cash+mark()
        missing=prior is not None and business_gap(prior,day,market)>1
        if missing:gaps.append(dict(start=prior,end=day))
        # Verify prior was the final business date using exchange calendar independently of available rows.
        new_month=prior is not None and (prior.year,prior.month)!=(day.year,day.month)
        month_end=prior.replace(day=monthrange(prior.year,prior.month)[1]) if prior else day
        signal=new_month and business_gap(prior,month_end,market)==0
        scheduled=signal and not missing
        if scheduled or (kind=='ladder' and matured and not missing):
            desired=allocation
            if kind=='ladder' and holdings:
                desired=[(long,1.)]
            targets=[]
            for t,w in desired:
                maturity=shift_month(day,round(t*12),False)
                if w and maturity>day:
                    df=curve.df(years(day,maturity))
                    targets.append((maturity,w,df))
            # Net same-maturity trades. Solve NAV after proportional fees on absolute turnover.
            existing={m:face*curve.df(years(day,m)) for m,face in holdings}
            retained=existing if kind=='ladder' and holdings else {}
            investable=cash if retained else before
            def changes(net):
                values=dict(retained)
                for m,w,_ in targets:values[m]=values.get(m,0)+net*w
                return {m:values.get(m,0)-existing.get(m,0) for m in values.keys()|existing.keys()}
            costs=lambda net:fee_bp/10000*sum(abs(v) for v in changes(net).values())
            net=brentq(lambda v:v+costs(v)-investable,0,investable) if investable>1e-10 else 0
            delta=changes(net)
            traded=sum(abs(v) for v in delta.values())
            if traded>1e-9:
                cost=costs(net)
                buys+=sum(max(0,v) for v in delta.values())
                sells+=sum(max(0,-v) for v in delta.values())
                fees+=cost
                cash-=sum(delta.values())+cost
                holdings=[(m,(existing.get(m,0)+v)/curve.df(years(day,m))) for m,v in delta.items()
                          if existing.get(m,0)+v>1e-9]
                trades.append(dict(signal=day if matured and not scheduled else prior,execution=day,notional=traded,cost=cost))
        nav=cash+mark()
        peak=max(peak,nav)
        drawdown=min(drawdown,nav/peak-1)
        series.append(dict(date=day,nav=nav,cash=cash))
        prior=day
    if not series:raise ValueError('기간 내 승인 가능한 관측 커브가 없습니다')
    mean=fsum(row['nav'] for row in series)/len(series)
    last=series[-1]['date']
    flows=[(years(last,maturity),face) for maturity,face in holdings]
    keys=risk(daily[last],flows,[],0.,0.)['keys'] if flows else []
    invested=series[-1]['nav']-series[-1]['cash']
    keys=[dict(node,krd=node['krd']*invested/series[-1]['nav']) for node in keys]
    return dict(strategy=kind,end_keys=keys,rows=series,trades=trades,gaps=gaps,costs=fees,
                mdd_pct=drawdown*100,turnover_pct=min(buys,sells)/mean*100,
                gross_buys=buys,gross_sells=sells,return_pct=series[-1]['nav']-100)
