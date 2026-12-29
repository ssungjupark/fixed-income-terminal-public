"""Public noncommercial KRW company bond terms. Never log upstream exceptions or URLs."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,date,timezone,timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from threading import Lock
from urllib.request import build_opener, HTTPRedirectHandler
from urllib.parse import unquote,urlencode
import json,os,time,re
from hashlib import sha256

SOURCE='https://www.data.go.kr/data/15043421/openapi.do'
ENDPOINT='https://apis.data.go.kr/1160100/GetBondTradInfoService_V2/getIssuIssuItemStat_V2'
KST=timezone(timedelta(hours=9))
SIZE=5000
LOCK=Lock()
cache=None
expires=0


class Block(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def fetch(day,page):
    key=os.getenv('FSC_BOND_ISSUE_API_KEY') or os.getenv('FSC_API_KEY') or os.getenv('DATA_GO_KR_KEY')
    if not key:
        raise ValueError('credential')
    params=dict(basDt=day,serviceKey=unquote(key.strip()),numOfRows=SIZE,pageNo=page,resultType='json')
    try:
        with build_opener(Block()).open(ENDPOINT+'?'+urlencode(params),timeout=14) as resp:
            response=json.load(resp,parse_float=str)['response']
    except Exception:
        raise ValueError('issue feed unavailable') from None
    status=str(response['header']['resultCode'])
    if status=='03' and page==1:
        return 0,[]
    if status not in ('00','0','0000'):
        raise ValueError('source error')
    b=response['body']
    count=int(b['totalCount'])
    rows=(b.get('items') or {}).get('item') or []
    if isinstance(rows,dict):
        rows=[rows]
    if int(b['pageNo'])!=page or len(rows)!=min(SIZE,count-SIZE*(page-1)):
        raise ValueError('page incomplete')
    return count,rows


def term(r,stamp):
    code=r['isinCd'].strip()
    if not re.fullmatch('KR[A-Z0-9]{9}[0-9]',code):
        raise ValueError('isin')
    digits=''.join(str(int(c,36)) for c in code)
    if sum(sum(divmod(int(n)*(1+i%2),10)) for i,n in enumerate(digits[::-1]))%10:
        raise ValueError('check digit')
    issue=date.fromisoformat(r['bondIssuDt'])
    maturity=date.fromisoformat(r['bondExprDt'])
    amount=int(r['bondIssuAmt'])
    coupon=Decimal(str(r['bondSrfcInrt']))
    if not issue<=stamp<maturity or not coupon.is_finite() or not 0<=coupon<=100 or amount<=0:
        raise ValueError('terms')
    name=r['isinCdNm'].strip()
    issuer=r['bondIsurNm'].strip()
    if not name or not issuer:
        raise ValueError('identity')
    reg=re.sub('[^0-9]','',str(r.get('crno','')))
    issuer_id=sha256(reg.encode()).hexdigest() if len(reg)==13 and len(set(reg))>1 else None
    return dict(isin=code,name=name,issuer=issuer,issuer_id=issuer_id,paid=issue.isoformat(),maturity=maturity.isoformat(),
                amount=str(amount),coupon=float(coupon),rate=r['irtChngDcdNm'].strip(),
                interest=r['bondIntTcdNm'].strip())


def collect(today,get=fetch):
    for offset in range(10):
        stamp=today-timedelta(days=offset)
        day=stamp.strftime('%Y%m%d')
        count,rows=get(day,1)
        # Older basDt values can contain only redemptions rather than a full inventory.
        if count>=10000:
            break
    else:
        raise ValueError('no full inventory')
    with ThreadPoolExecutor(max_workers=3) as pool:
        for total,page in pool.map(lambda n:get(day,n),range(2,(count+SIZE-1)//SIZE+1)):
            if total!=count:
                raise ValueError('inventory changed')
            rows.extend(page)
    if len(rows)!=count or any(r['basDt']!=day for r in rows):
        raise ValueError('date mismatch')
    selected={}
    excluded=0
    for r in rows:
        if r['scrsItmsKcdNm']!='일반회사채' or r['bondIssuCurCd']!='KRW':
            continue
        try:
            t=term(r,stamp)
        except (InvalidOperation,KeyError,ValueError,TypeError):
            excluded+=1
            continue
        if t['isin'] in selected:
            raise ValueError('duplicate ISIN')
        selected[t['isin']]=t
    if len(selected)<1000:
        raise ValueError('partial inventory')
    return dict(day=stamp.isoformat(),checked=datetime.now(KST).isoformat(),total=count,excluded=excluded,
                source=SOURCE,notice='금융위원회 채권발행정보 · 한국예탁결제원 · 공공누리 제2유형 · 비상업용 · 원화 일반회사채 가공',
                rows=sorted(selected.values(),key=lambda t:t['isin']))


def get_feed():
    global cache,expires
    with LOCK:
        if cache is None or time.monotonic()>=expires:
            saved=cache or json.loads(Path(__file__).with_name('issue_snapshot.json').read_text(encoding='utf8'))
            try:
                live=collect(datetime.now(KST).date())
                if live['day']<saved['day']:
                    raise ValueError('older')
                cache=dict(live,fallback=False)
                expires=time.monotonic()+3600
            except Exception:
                cache=dict(saved,fallback=True)
                expires=time.monotonic()+300
        return cache
