"""Owner-only, uncached FSC client for the production domain."""
from datetime import date, datetime, timedelta, timezone
import hashlib
import hmac
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler
import json
import os
from pathlib import Path
import re
import secrets
import time
from urllib.parse import parse_qs, unquote, urlencode
from urllib.request import build_opener, HTTPRedirectHandler

HOST = 'fixed-income-terminal-public.vercel.app'
LOCAL = 'http://127.0.0.1:8000'
SESSION = '__Host-fit-fsc'
LIFE = 30 * 86400
ENDPOINT = 'https://apis.data.go.kr/1160100/GetBondSecuritiesInfoService_V2/getBondPriceInfo_V2'
FIELDS = 'basDt mrktCtg xpYrCnt itmsCtg isinCd itmsNm clprPrc clprBnfRt trqu hiprPrc loprPrc'.split()


def secret():
    return os.environ.get('FSC_PAIR_SECRET','').strip()


def configured():
    return len(secret()) >= 64 and bool(os.environ.get('FSC_API_KEY','').strip())


def sign(purpose, payload):
    return hmac.new(secret().encode(), f'{HOST}|{purpose}|{payload}'.encode(), hashlib.sha256).hexdigest()


def valid(token, purpose, lifetime):
    if not configured() or not re.fullmatch(r'[0-9]{10}\.[a-f0-9]{48}\.[a-f0-9]{64}', token):
        return False
    payload, sig = token.rsplit('.',1)
    age = int(time.time()) - int(payload.split('.')[0])
    return -15 <= age < lifetime and hmac.compare_digest(sign(purpose,payload),sig)


def cookie(clear=False):
    payload=f'{int(time.time())}.{secrets.token_hex(24)}'
    value='' if clear else payload+'.'+sign('session',payload)
    return f'{SESSION}={value}; Path=/; Max-Age={0 if clear else LIFE}; Secure; HttpOnly; SameSite=Lax'


def owner(header):
    try:
        item=SimpleCookie(header).get(SESSION)
        return bool(item and valid(item.value,'session',LIFE))
    except Exception:
        return False


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def terms():
    return json.loads((Path(__file__).resolve().parents[1]/'desk/ktb_terms.json').read_text(encoding='utf8'))


def query(body):
    if set(body) != {'bond','market','start','end'}:
        raise ValueError()
    bond=next((b for b in terms() if b['bond_id']==body['bond'] and b['source_id']=='mofe_ktb_notice'),None)
    market=body['market']
    today=datetime.now(timezone(timedelta(hours=9))).date()
    first,last=date.fromisoformat(body['start']),date.fromisoformat(body['end'])
    if (not bond or market not in ('KTS','일반채권') or not date.fromisoformat(bond['issue'])<=first<=last<today
            or last>=date.fromisoformat(bond['maturity']) or (last-first).days>730):
        raise ValueError()
    return dict(beginBasDt=first.strftime('%Y%m%d'),endBasDt=(last+timedelta(days=1)).strftime('%Y%m%d'),
                mrktCtg=market,likeItmsNm=bond['bond_id'][4:14])


def retrieve(params):
    # Never forward client URLs, error text or credentials.
    params=dict(params,serviceKey=unquote(os.environ['FSC_API_KEY'].strip()),resultType='json')
    with build_opener(NoRedirect()).open(ENDPOINT+'?'+urlencode(params),timeout=14) as f:
        return json.load(f,parse_float=str)['response']


def collect(params):
    rows=[]
    count=None
    for page in range(1,5):
        response=retrieve(dict(params,pageNo=page,numOfRows=500))
        code=str(response['header']['resultCode'])
        if code=='03' and page==1:
            return []
        if code not in ('00','0','0000'):
            raise ValueError()
        body=response['body']
        n=int(body['totalCount'])
        if not 0<=n<=1500 or count not in (None,n) or int(body['pageNo'])!=page:
            raise ValueError()
        count=n
        items=(body.get('items') or {}).get('item') or []
        for item in items if isinstance(items,list) else [items]:
            row={f:str(item.get(f,'')).strip() for f in FIELDS}
            if (not re.fullmatch('[0-9]{8}',row['basDt']) or row['mrktCtg']!=params['mrktCtg']
                    or params['likeItmsNm'] not in row['itmsNm'] or not re.fullmatch('KR[A-Z0-9]{10}',row['isinCd'])):
                raise ValueError()
            rows.append(row)
        if len(rows)==count:
            return [r for r in rows if params['beginBasDt']<=r['basDt']<params['endBasDt']]
        if not items or len(rows)>count:
            raise ValueError()
    raise ValueError()


class handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self,status,value,session=None,redirect=False):
        data=json.dumps(value,allow_nan=False,separators=(',',':')).encode()
        self.send_response(status)
        self.send_header('Cache-Control','private, no-store, max-age=0')
        self.send_header('Vercel-CDN-Cache-Control','no-store')
        self.send_header('Vary','Cookie, Origin')
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        if session:
            self.send_header('Set-Cookie',session)
        if redirect:
            self.send_header('Location','/strategies?method=transactions')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        ok=self.headers.get('Host')==HOST and owner(self.headers.get('Cookie',''))
        self.send(200,dict(connected=ok))

    def do_POST(self):
        if self.headers.get('Host')!=HOST or not configured():
            return self.send(403,dict(error='private'))
        size=self.headers.get('Content-Length','')
        if not size.isdigit() or not 0<int(size)<=1024:
            return self.send(400,dict(error='request'))
        origin=self.headers.get('Origin')
        kind=self.headers.get_content_type()
        raw=self.rfile.read(int(size))
        if origin==LOCAL and kind=='application/x-www-form-urlencoded':
            ticket=parse_qs(raw.decode('ascii','ignore')).get('ticket',[''])[0]
            if not valid(ticket,'link',60):
                return self.send(403,dict(error='expired'))
            return self.send(303,{},cookie(),True)
        if origin!='https://'+HOST or kind!='application/json':
            return self.send(403,dict(error='origin'))
        if not owner(self.headers.get('Cookie','')):
            return self.send(401,dict(error='private'))
        try:
            body=json.loads(raw)
            if body=={'action':'disconnect'}:
                return self.send(200,dict(connected=False),cookie(True))
            if body.get('action')=='credit':
                from scripts.credit_data import tape
                try:
                    result=tape(body,retrieve)
                except Exception:
                    return self.send(502,dict(error='source'))
                return self.send(200,result)
            params=query(body)
        except Exception:
            return self.send(400,dict(error='request'))
        try:
            rows=collect(params)
        except Exception:
            return self.send(502,dict(error='source'))
        self.send(200,dict(rows=rows,checked=datetime.now(timezone.utc).isoformat()))
