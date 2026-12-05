"""Standard-library implementation of the validated log-DF curve for the browser."""
from bisect import bisect_left
from dataclasses import dataclass
from math import exp, log, fsum

def interpolate(t,x,y):
    i=bisect_left(x,t)
    if not i:return y[0]
    if i==len(x):return y[-1]
    return y[i-1]+(y[i]-y[i-1])*(t-x[i-1])/(x[i]-x[i-1])

def bracket_root(fn,a,b):
    fa,fb=fn(a),fn(b)
    if fa==0:return a
    if fb==0:return b
    if fa*fb>0:raise ValueError('해가 지원 범위 밖입니다')
    for _ in range(140):
        m=(a+b)/2
        v=fn(m)
        if v==0 or b-a<=1e-13:return m
        if (v>0)==(fa>0):a,fa=m,v
        else:b=m
    return (a+b)/2

@dataclass(frozen=True)
class Curve:
    times:tuple
    logs:tuple
    def df(self,t):
        if not 0<=t<=self.times[-1]+1e-10:raise ValueError('할인곡선 지원 만기 초과')
        return exp(interpolate(t,(0,*self.times),(0,*self.logs)))

def bootstrap(quotes):
    times=[];logs=[]
    for t,r in sorted(quotes):
        if t<.5:continue
        n=round(t*2)
        if n!=t*2:continue
        def err(last):
            c=Curve((*times,t),(*logs,last))
            return c.df(t)+r/2*fsum(c.df(j/2) for j in range(1,n+1))-1
        x=bracket_root(err,-35,12)
        if abs(err(x))*100>1e-8:raise ValueError('파채 재가격 기준 미달')
        times.append(t);logs.append(x)
    if len(times)<3 or times[0]!=.5:raise ValueError('할인곡선 관측 부족')
    return Curve(tuple(times),tuple(logs))

def pv(curve,flows,nodes=(),spread_bp=0.):
    def shock(t):
        return interpolate(t,[v[0] for v in nodes],[v[1] for v in nodes]) if nodes else 0.
    return fsum(amount*curve.df(t)*exp(-t*(shock(t)+spread_bp)/10000) for t,amount in flows)

def risk(curve,flows,nodes,spread,spread_shock):
    base=pv(curve,flows,spread_bp=spread)
    moved=pv(curve,flows,nodes,spread)
    end=pv(curve,flows,nodes,spread+spread_shock)
    keys=[]
    for i,t in enumerate(curve.times):
        basis=[(x,float(i==j)) for j,x in enumerate(curve.times)]
        delta=(pv(curve,flows,[(x,-b) for x,b in basis],spread)-pv(curve,flows,basis,spread))/2
        keys.append(dict(years=t,kr01=delta,krd=delta/base*10000))
    return dict(base=base,shocked=end,pnl=end-base,curve_pnl=moved-base,spread_pnl=end-moved,keys=keys)
