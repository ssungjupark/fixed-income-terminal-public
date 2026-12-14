"""Research discount curves. Rates are decimals and node shocks are basis points."""
from dataclasses import dataclass
from math import exp, log, fsum, isfinite
import numpy as np
from scipy.optimize import brentq, least_squares


@dataclass(frozen=True)
class Curve:
    times: tuple
    logs: tuple

    def __post_init__(self):
        if (not self.times or len(self.times) != len(self.logs)
                or any(not isfinite(x) for x in (*self.times, *self.logs))
                or any(a >= b for a, b in zip((0, *self.times), self.times))):
            raise ValueError('곡선 노드의 만기와 할인계수를 확인하세요')

    def df(self, t):
        if not 0 <= t <= self.times[-1] + 1e-10:
            raise ValueError('승인 커브 범위를 벗어난 현금흐름')
        return exp(float(np.interp(t, (0, *self.times), (0, *self.logs))))

    def nodes(self):
        prev, last = 0., 1.
        rows = []
        for t in self.times:
            df = self.df(t)
            rows.append(dict(years=t, df=df, zero_pct=-100*log(df)/t,
                             forward_pct=100*(last/df-1)/(t-prev), forward_start=prev))
            prev, last = t, df
        return rows


KTB_TENORS = (1, 2, 3, 5, 10, 20, 30, 50)
KTB_COUPON = .03


def standard_price(t, ytm, frequency=2):
    """Model quote per 100 for a regular bond settling on its coupon date."""
    count = round(t*frequency)
    coupon = 100*KTB_COUPON/frequency
    discount = 1/(1+ytm/frequency)
    return fsum(coupon*discount**i for i in range(1, count+1)) + 100*discount**count


def ktb_curve(quotes):
    ordered = sorted(quotes)
    if tuple(t for t, _ in ordered) != KTB_TENORS:
        raise ValueError('국고채 8개 만기 중 누락 또는 중복')
    if any(not isfinite(y) or y <= -2 for _, y in ordered):
        raise ValueError('국고채 금리 범위 오류')
    return bootstrap(ordered, standard=True)


def bootstrap(quotes, frequency=2, *, standard=False):
    times, logs, errors = [], [], []
    for t, rate in sorted(quotes):
        count = round(t*frequency)
        if count < 1 or abs(count-t*frequency)>1e-8 or (times and t<=times[-1]):
            raise ValueError('중복 또는 쿠폰 주기와 일치하지 않는 만기')
        grid=np.arange(1,count+1,dtype=float)/frequency
        known_times=(0.,*times,t)
        coupon = KTB_COUPON if standard else rate
        target = standard_price(t, rate, frequency) if standard else 100.
        def residual(endpoint):
            discounts=np.exp(np.interp(grid,known_times,(0.,*logs,endpoint)))
            return 100*(discounts[-1]+coupon/frequency*discounts.sum())-target
        endpoint = brentq(residual, -35., 12., xtol=1e-14)
        errors.append(residual(endpoint))
        times.append(t)
        logs.append(endpoint)
    if len(times)<2 or max(abs(v) for v in errors)>1e-8:
        raise ValueError('재가격 오차 또는 만기 수 미달')
    return Curve(tuple(times),tuple(logs)), errors


def ns_values(t, params):
    t = np.asarray(t,dtype=float)
    b0,b1,b2,tau = params[:4]
    def factors(scale):
        x = t/scale
        a = -np.expm1(-x)/x
        return a, a-np.exp(-x)
    a,b = factors(tau)
    result = b0 + b1*a + b2*b
    if len(params)==6:
        result += params[4]*factors(params[5])[1]
    return result


def fit_quotes(quotes, model, par=False):
    """Fit observed yields directly or reprice semiannual par bonds from fitted zeros."""
    if model=='points':
        return dict(status='관측점',model='points',rows=[])
    t=np.array([x for x,_ in quotes])
    rates=np.array([r for _,r in quotes])
    if model=='NSS' and 5<=len(set(t))==len(t)<7:
        fallback=fit_quotes(quotes,'NS',par)
        fallback['status']='NSS 만기 부족 · '+fallback['status']
        return fallback
    if len(set(t))!=len(t) or len(t)<(7 if model=='NSS' else 5):
        return dict(status='만기 수 부족 또는 중복',model='points',rows=[])
    if par:
        grid=np.arange(1,round(max(t)*2)+1)/2
        idx=np.rint(t*2).astype(int)-1
    def predicted(p):
        if not par:return ns_values(t,p)
        df=np.exp(-ns_values(grid,p)*grid)
        return (1-df[idx])*2/np.cumsum(df)[idx]
    best=None
    for tau,other in [(1.,5.),(3.,12.),(.3,2.)]:
        guess=[rates[-1],rates[0]-rates[-1],0.,tau]
        lower=[-1.,-1.,-1.,.05]
        upper=[1.,1.,1.,30.]
        if model=='NSS':
            guess += [0.,other]
            lower += [-1.,.05]
            upper += [1.,30.]
        result=least_squares(lambda p:(predicted(p)-rates)*10000,guess,
                             bounds=(lower,upper),max_nfev=300)
        if result.success and (best is None or result.cost<best.cost):best=result
    if best is not None:
        fitted=predicted(best.x)
        errors=(fitted-rates)*10000
        rms=float(np.sqrt(np.mean(errors**2)))
        peak=float(max(abs(errors)))
        if rms<=5 and peak<=15:
            return dict(status='평탄 · 계수 식별 제한' if np.ptp(rates)<1e-9 else '적합',
                        model=model,parameters=best.x.tolist(),rmse_bp=rms,max_bp=peak,
                        rows=[dict(years=float(x),fit_pct=float(y*100),residual_bp=float(e))
                              for x,y,e in zip(t,fitted,errors)])
    if model=='NSS':
        fallback=fit_quotes(quotes,'NS',par)
        fallback['status']='NSS 잔차/수렴 기준 미달 · '+fallback['status']
        return fallback
    return dict(status='잔차/수렴 기준 미달',model='points',rows=[])


def shock_at(t, nodes):
    if not nodes:return 0.
    return float(np.interp(t,[x for x,_ in nodes],[v for _,v in nodes]))


def pv(curve, flows, nodes=(), spread_bp=0.):
    return fsum(amount*curve.df(t)*exp(-t*(shock_at(t,nodes)+spread_bp)/10000)
                for t,amount in flows)


def z_spread(curve, flows, dirty):
    if dirty<=0:raise ValueError('가격은 양수여야 합니다')
    return brentq(lambda s:pv(curve,flows,spread_bp=s)-dirty,-20000,100000)


def risk(curve,flows,nodes,spread,spread_shock):
    base=pv(curve,flows,spread_bp=spread)
    moved=pv(curve,flows,nodes,spread)
    end=pv(curve,flows,nodes,spread+spread_shock)
    keys=[]
    for i,t in enumerate(curve.times):
        basis=[(x,float(i==j)) for j,x in enumerate(curve.times)]
        delta=(pv(curve,flows,[(x,-b) for x,b in basis],spread)
               -pv(curve,flows,basis,spread))/2
        keys.append(dict(years=t,kr01=delta,krd=delta/base*10000))
    dv=(pv(curve,flows,spread_bp=spread-1)-pv(curve,flows,spread_bp=spread+1))/2
    return dict(base=base,shocked=end,curve_pnl=moved-base,spread_pnl=end-moved,
                pnl=end-base,parallel_dv01=dv,keys=keys,z_spread_bp=spread)
