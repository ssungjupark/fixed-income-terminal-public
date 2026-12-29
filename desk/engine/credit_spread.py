"""Same-day KRW corporate G-spreads and issuer-relative screening."""
from datetime import date
from math import isfinite
from statistics import median
import re

TENORS=(1,2,3,5,10,20,30,50)
EXCLUDE=re.compile(r'사모|후순|신종|영구|전환|교환|신주|분리|비분리|옵션|풋|콜|조건부|자본증권|보증부|담보|상각|CB|BW|EB|FRN|\(후|\(신\)',re.I)


def interpolate(points,x):
    if x in points:
        return points[x],x,x
    below=[k for k in points if k<x]
    above=[k for k in points if k>x]
    if not below or not above:
        return None,None,None
    a,b=max(below),min(above)
    return points[a]+(points[b]-points[a])*(x-a)/(b-a),a,b


def analyze(day,quotes,terms,curve):
    stamp=date.fromisoformat(day)
    nodes={float(t):100*float(v) for t,v in curve}
    if tuple(sorted(nodes))!=TENORS or len(curve)!=8 or not all(isfinite(v) for v in nodes.values()):
        raise ValueError('거래일과 일치하는 국고채 8개 만기가 필요합니다.')
    catalog={t['isin']:t for t in terms}
    if len(catalog)!=len(terms):
        raise ValueError('발행 종목 중복')
    rows=[]
    seen=set()
    for q in quotes:
        code=q['isin']
        if code in seen or q['day']!=day:
            raise ValueError('거래일 또는 ISIN 중복 확인 필요')
        seen.add(code)
        t=catalog.get(code)
        if not t or not t['paid']<=day<t['maturity'] or int(q['volume'])<=0:
            continue
        maturity=date.fromisoformat(t['maturity'])
        years=(maturity-stamp).days/365.25
        y=float(q['ytm']) if q['ytm'] is not None else None
        if y is not None and not isfinite(y):
            raise ValueError('유효하지 않은 금리')
        risk=t['rate']!='고정' or t['interest']!='이표채' or EXCLUDE.search(t['name']) or EXCLUDE.search(q['name'])
        gov,lo,hi=interpolate(nodes,years)
        reason='구조·사모 제외' if risk else '금리 없음' if y is None else '만기 범위 밖' if gov is None else ''
        rows.append(dict(isin=code,name=t['name'],alias=q['name'],issuer=t['issuer'],maturity=t['maturity'],
                         years=years,volume=q['volume'],ytm=y,gov=gov,lower=lo,upper=hi,plain=not bool(risk),
                         spread=None if reason else (y-gov)*100,reason=reason,relative=None,fair=None,peers=[]))
    groups={}
    for r in rows:
        if r['spread'] is not None:
            groups.setdefault(r['issuer'],[]).append(r)
    for group in groups.values():
        for row in group:
            others={}
            for r in group:
                if r is not row:
                    others.setdefault(r['years'],[]).append(r)
            inputs={k:median(x['spread'] for x in v) for k,v in others.items()}
            fair,a,b=interpolate(inputs,row['years'])
            if fair is None or a==b and len(others[a])<2:
                row['reason']='비교물 부족'
                continue
            row['peers']=[x['isin'] for k in sorted({a,b}) for x in others[k]]
            row['fair']=fair
            row['relative']=row['spread']-fair
    return dict(day=day,rows=rows,nodes=sorted(nodes.items()))
