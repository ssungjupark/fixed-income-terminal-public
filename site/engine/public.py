from datetime import date
from math import isfinite,log1p
import json
from engine.bonds import Terms,evaluate
from engine.curves import Curve,risk
from engine.strategy import zero_carry,backtest
from engine import market

def initialize(raw):
    global feed
    feed=json.loads(raw)
    market.CLOSED=set(feed['closed'])

def num(p,k,lo,hi):
    v=float(p[k])
    if not isfinite(v) or not lo<=v<=hi:raise ValueError('입력 범위 확인 · '+k)
    return v

def run(action,p):
    if action=='price':
        d=date.fromisoformat
        term=Terms(d(p['issue']),d(p['issue']),d(p['maturity']),num(p,'coupon',0,30)/100,int(p['frequency']),'GEN_PERIODIC','KRW')
        if term.frequency not in (1,2,4) or (term.maturity-term.issue).days>36525:raise ValueError('지급 주기 또는 만기 범위 오류')
        r=evaluate(term,d(p['settle']),p['kind'],num(p,'value',-50,10000),num(p,'face',1,1e14),num(p,'shock',-1000,1000))
        return {k:r[k] for k in ['clean','dirty','accrued','ytm_pct','macaulay','modified','convexity','dv01_position','shock_pnl','flows']}
    if action=='backtest':
        start,end=p['start'],p['end']
        if start>=end:raise ValueError('종료일은 시작일 이후여야 합니다')
        daily={date.fromisoformat(d):Curve(tuple(v[0]),tuple(v[1])) for d,v in feed['zeros'].items() if start<=d<=end}
        if len(daily)<2:raise ValueError('선택 기간 내 관측이 부족합니다')
        results=[]
        for k in ('bullet','barbell','ladder'):
            r=backtest(daily,k,num(p,'short',.5,29),num(p,'target',.5,29),num(p,'long',.5,29),num(p,'fee',0,100))
            results.append(r)
        return results
    if action=='scenario':
        if p['curve']=='T06':c=Curve((1.,2.),(-log1p(.03),-2*log1p(.04)))
        else:
            x,y=feed['zeros'][p['date']]
            c=Curve(tuple(x),tuple(y))
        t=num(p,'tenor',.25,c.times[-1])
        shock=num(p,'shock',-1000,1000)
        nodes=[(c.times[0],shock)] if p['shape']=='parallel' else [(c.times[0],-shock),(c.times[-1],shock)]
        s=num(p,'spread',-500,1000)
        return {'risk':risk(c,[(t,100.)],nodes,0.,s),
                'carry':zero_carry(c,t,num(p,'months',1,120)/12,num(p,'funding',-10,30),num(p,'reinvest',-10,30),num(p,'cost',0,10),nodes,0.,s)}
    raise ValueError('지원하지 않는 계산입니다')

def dispatch(action,payload):
    return json.dumps(run(action,json.loads(payload)),default=str,allow_nan=False)
