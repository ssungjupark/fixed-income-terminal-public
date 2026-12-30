"""KRW credit paper subledger v1. T+0, quarterly schedule, full-price scenario repricing."""
from calendar import monthrange
from datetime import date
from decimal import Decimal as D, ROUND_HALF_UP
from math import isfinite
import re
from engine.credit_spread import EXCLUDE


def number(x, low, high):
    try:
        v=float(x)
    except (ValueError,TypeError):
        raise ValueError('수치 입력을 확인하세요.') from None
    if isinstance(x,bool) or not isfinite(v) or not low<=v<=high or str(x).strip()=='':
        raise ValueError(f'{low} ~ {high} 범위를 확인하세요.')
    return v


def won(x):
    return int(D(str(x)).quantize(D(1),rounding=ROUND_HALF_UP))


def schedule(t):
    start,end=map(date.fromisoformat,(t['paid'],t['maturity']))
    n=(end.year-start.year)*12+end.month-start.month
    if (not re.fullmatch(r'KR[A-Z0-9]{10}',t['isin']) or t.get('rate')!='고정'
        or t.get('interest')!='이표채' or EXCLUDE.search(t['name']) or n<3 or n>600 or n%3
        or start.day!=min(end.day,monthrange(start.year,start.month)[1])):
        raise ValueError('정기 분기 이표로 모형화 가능한 고정금리 일반회사채만 지원합니다.')
    number(t['coupon'],0,40)
    dates=[]
    for i in range(0,n+1,3):
        y,m=divmod(end.year*12+end.month-1-i,12)
        dates.append(date(y,m+1,min(end.day,monthrange(y,m+1)[1])).isoformat())
    return dates[::-1]


def price(t,day,y):
    dates=schedule(t)
    if not dates[0]<=day<dates[-1]:
        raise ValueError('발행일 이상, 만기일 미만 날짜를 선택하세요.')
    j=next(i for i,d in enumerate(dates) if d>day)
    prev,nxt=map(date.fromisoformat,dates[j-1:j+1])
    frac=(nxt-date.fromisoformat(day)).days/(nxt-prev).days
    count=len(dates)-j
    base=1+y/400
    return round(sum(25*float(t['coupon'])/base**(frac+i) for i in range(count))
                 +10000/base**(frac+count-1),8)


def implied(t,day,p):
    lo,hi=-5.,60.
    for _ in range(40):
        mid=(lo+hi)/2
        if price(t,day,mid)>p:
            lo=mid
        else:
            hi=mid
    return (lo+hi)/2


def run(b):
    day=b['day']
    date.fromisoformat(day)
    events=b.get('events',[])
    if len(events)>500 or len({x['id'] for x in events})!=len(events):
        raise ValueError('중복 주문 또는 전표 500건 초과')
    active=[]
    for e in events:
        if e.get('reverse'):
            if not active or active[-1]['id']!=e['reverse']:
                raise ValueError('마지막 유효 체결만 취소할 수 있습니다.')
            active.pop()
        else:
            active.append(e)
    quotes={q['isin']:q for q in b.get('quotes',[]) if q['day']==day and q.get('ytm') is not None}
    def observed(code):
        q=quotes.get(code)
        if q and not EXCLUDE.search(q['name']) and int(q['volume'])>0:
            return number(q['ytm'],-5,60)
        return None
    ticket=b.get('ticket')
    order=None
    if ticket:
        t=ticket['term']
        code=t['isin']
        y=observed(code) if ticket['market'] else number(ticket['yield'],-5,60)
        if y is None:
            raise ValueError('선택일의 거래수익률이 없습니다. 가정 수익률을 입력하세요.')
        p=price(t,day,y)
        qty=number(ticket['units'],1,10000000)
        if not qty.is_integer():
            raise ValueError('액면 만원 단위로 입력하세요.')
        qty=int(qty)
        if ticket['market'] and qty*10000+sum(e['units']*10000 for e in active if e['day']==day and e['term']['isin']==code and e['market'])>int(quotes[code]['volume']):
            raise ValueError('당일 누적 모의 체결이 관측 거래량을 초과합니다.')
        gross=won(D(str(p))*qty)
        fee=won(D(gross)*D(str(number(ticket['fee'],0,100)))/10000)
        order=dict(id=ticket['id'],term=t,day=day,side=ticket['side'],units=qty,price=p,
                   gross=gross,fee=fee,market=ticket['market'],model='KR-Q1')
        if order['id'] in {e['id'] for e in events} or len(events)>=500:
            raise ValueError('중복 주문 또는 전표 한도 초과')
        active.append(order)
    lots={}
    terms={}
    last={}
    cash=1000000000
    realized=income=fees=0
    flows=[]
    previous=''
    def settle(until):
        nonlocal income,cash,realized
        for code,queue in lots.items():
            if not queue:
                continue
            t=terms[code]
            qty=sum(x[0] for x in queue)
            for d in schedule(t)[1:]:
                if previous<d<=until:
                    coupon=won(D(str(t['coupon']))*25*qty)
                    income+=coupon
                    cash+=coupon
                    principal=0
                    if d==t['maturity']:
                        principal=qty*10000
                        cash+=principal
                        realized+=principal-sum(x[1] for x in queue)
                        queue.clear()
                    flows.append(dict(day=d,name=t['name'],coupon=coupon,principal=principal))
    for e in active:
        t=e['term']
        code=t['isin']
        stamp=e['day']
        if not previous<=stamp<=day:
            raise ValueError('마지막 거래일 이후를 조회하세요. 거래는 날짜순으로 입력합니다.')
        if not t['paid']<=stamp<t['maturity'] or e['model']!='KR-Q1':
            raise ValueError('거래일 또는 모형 버전 오류')
        if code in terms and terms[code]!=t:
            raise ValueError('종목 발행조건 변경을 확인하세요.')
        schedule(t)
        settle(stamp)
        previous=stamp
        terms[code]=t
        queue=lots.setdefault(code,[])
        qty,gross,fee=e['units'],e['gross'],e['fee']
        if type(qty)!=int or qty<=0 or gross!=won(D(str(e['price']))*qty) or not 0<=fee<=gross:
            raise ValueError('전표 수량 또는 금액 오류')
        fees+=fee
        if e['side']=='buy':
            if gross+fee>cash:
                raise ValueError('매수 가능 현금이 부족합니다.')
            cash-=gross+fee
            queue.append([qty,gross+fee])
        elif e['side']=='sell':
            if qty>sum(x[0] for x in queue):
                raise ValueError('보유 액면 초과 · 공매도 불가')
            cash+=gross-fee
            realized+=gross-fee
            while qty:
                lot=queue[0]
                used=min(qty,lot[0])
                basis=won(D(lot[1])*used/lot[0])
                realized-=basis
                lot[0]-=used
                lot[1]-=basis
                qty-=used
                if not lot[0]:
                    queue.pop(0)
        else:
            raise ValueError('매매 방향 오류')
        last[code]=e
    settle(day)
    rate=number(b.get('rate',0),-300,1000)
    spread=number(b.get('spread',50),-300,2000)
    steps=number(b.get('steps',1),0,5)
    if not steps.is_integer():
        raise ValueError('등급 하락 단계는 정수로 입력하세요.')
    jump=steps*number(b.get('jump',50),0,500)
    target=b.get('target','')
    rows=[]
    for code,queue in lots.items():
        if not queue:
            continue
        t=terms[code]
        qty=sum(x[0] for x in queue)
        cost=sum(x[1] for x in queue)
        mark=observed(code)
        source='거래수익률'
        if mark is None or (last[code]['day']==day and not last[code]['market']):
            e=last[code]
            mark=implied(t,e['day'],e['price'])
            source=e['day']+' 체결금리 유지'
        def value(bp):
            return won(D(str(price(t,day,mark+bp/100)))*qty)
        mv=value(0)
        shock=jump if not target or target==(t.get('issuer_id') or code) else 0
        rows.append(dict(isin=code,name=t['name'],issuer=t['issuer'],key=t.get('issuer_id') or code,
                         units=qty,cost=cost,value=mv,pnl=mv-cost,source=source,ytm=round(mark,5),
                         dv01=(value(-1)-value(1))/2,rate=value(rate)-mv,spread=value(spread)-mv,
                         downgrade=value(shock)-mv,combined=value(rate+spread+shock)-mv))
    totals={k:sum(r[k] for r in rows) for k in ['value','pnl','dv01','rate','spread','downgrade','combined']}
    nav=cash+totals['value']
    if nav-1000000000!=realized+income+totals['pnl']:
        raise ValueError('장부 대사 오류')
    for r in rows:
        r['weight']=round(100*sum(i['value'] for i in rows if i['key']==r['key'])/nav,2)
    return dict(day=day,order=order,cash=cash,nav=nav,net=nav-1000000000,fees=fees,
                realized=realized,income=income,flows=sorted(flows,key=lambda f:f['day']),
                positions=rows,totals=totals,last=active[-1]['id'] if active else None)
