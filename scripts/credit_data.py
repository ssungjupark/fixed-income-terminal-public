"""FSC daily exchange tape. Only read through an authenticated adapter."""
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
import re

KST=timezone(timedelta(hours=9))


def valid_isin(value):
    if not re.fullmatch('KR6[A-Z0-9]{8}[0-9]',value):
        return False
    digits=''.join(str(int(c,36)) for c in value)
    return sum(sum(divmod(int(n)*(1+i%2),10)) for i,n in enumerate(digits[::-1]))%10==0


def number(value):
    n=Decimal(str(value).strip())
    if not n.is_finite():
        raise ValueError('Invalid numeric field')
    return n


def parse(r):
    code=r['isinCd']
    if not valid_isin(code) or r['mrktCtg']!='일반채권':
        raise ValueError('Issue mismatch')
    price,low,high,qty,amount=[number(r[k]) for k in ('clprPrc','loprPrc','hiprPrc','trqu','trPrc')]
    if not 0<low<=price<=high or not qty>0 or int(qty)!=qty or amount<=0:
        raise ValueError('Invalid range')
    y=str(r.get('clprBnfRt') or '').strip()
    rate=number(y) if y not in ('','-') else None
    return dict(isin=code,name=r['itmsNm'].strip(),day=date.fromisoformat(r['basDt']).isoformat(),
                price=str(price),low=str(low),high=str(high),volume=str(int(qty)),amount=str(amount),
                ytm=str(rate) if rate is not None and rate!=0 else None)


def tape(body, fetch):
    if set(body)-{'action','day','isin','name'} or body.get('action')!='credit':
        raise ValueError('Invalid request')
    today=datetime.now(KST).date()
    last=date.fromisoformat(body['day']) if body.get('day') else today-timedelta(days=1)
    if last>=today or last<date(2020,1,1):
        raise ValueError('Invalid date')
    code=body.get('isin','')
    name=body.get('name','')
    if (code and not valid_isin(code)) or (name and not re.fullmatch('[가-힣A-Za-z0-9-]{2,45}',name)):
        raise ValueError('Invalid issue')
    history=bool(code or name)
    first=last-timedelta(days=179 if history else 0 if body.get('day') else 7)
    params=dict(mrktCtg='일반채권')
    if first==last:
        params.update(basDt=last.strftime('%Y%m%d'))
    else:
        params.update(beginBasDt=first.strftime('%Y%m%d'),endBasDt=(last+timedelta(days=1)).strftime('%Y%m%d'))
    if code:
        params['isinCd']=code
    elif name:
        params['likeItmsNm']=name.removeprefix('씨제이') if name.startswith('씨제이씨지브이') else name
    seen=set()
    records=[]
    excluded=count=0
    total=None
    days=set()
    for page in range(1,9):
        data=fetch(dict(params,pageNo=page,numOfRows=1000))
        result=str(data['header']['resultCode'])
        if result=='03' and page==1:
            break
        if result not in ('00','0','0000'):
            raise ValueError('Source unavailable')
        b=data['body']
        if int(b['pageNo'])!=page or total not in (None,int(b['totalCount'])):
            raise ValueError('Page mismatch')
        total=int(b['totalCount'])
        items=(b.get('items') or {}).get('item') or []
        for r in items if isinstance(items,list) else [items]:
            count+=1
            day=date.fromisoformat(r['basDt'])
            if not first<=day<=last or r['mrktCtg']!='일반채권':
                raise ValueError('Source range')
            days.add(str(day))
            if not r['isinCd'].startswith('KR6') or code and code!=r['isinCd']:
                continue
            if name and name!=''.join(r['itmsNm'].split()):
                continue
            try:
                q=parse(r)
            except (ValueError,KeyError,InvalidOperation):
                excluded+=1
                continue
            key=(q['day'],q['isin'])
            if key in seen:
                raise ValueError('Duplicate issue')
            seen.add(key)
            records.append(q)
        if count==total:
            break
        if not items or count>total:
            raise ValueError('Incomplete page')
    else:
        raise ValueError('Too many pages')
    if history and len({r['isin'] for r in records})>1:
        raise ValueError('Ambiguous issue')
    asof=max(days,default=None)
    if not history:
        records=[r for r in records if r['day']==asof]
    return dict(day=asof,first=str(first),end=str(last),checked=datetime.now(KST).isoformat(),
                excluded=excluded,rows=sorted(records,key=lambda q:(q['day'],int(q['volume'])),reverse=True))
