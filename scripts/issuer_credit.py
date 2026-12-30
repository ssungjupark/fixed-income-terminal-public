"""Verified issuer filings and face-value maturity buckets. Monetary output in KRW 100m."""
import os
import hashlib
import json
import re
from datetime import date, datetime, timedelta, timezone
from calendar import monthrange
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from functools import lru_cache
import httpx
from bs4 import BeautifulSoup

KST = timezone(timedelta(hours=9))
OPEN = 'https://opendart.fss.or.kr'
DART = 'https://dart.fss.or.kr'
UNITS = {'원':1,'천원':1000,'백만원':1000000,'억원':100000000}
FIELDS = {
    'bs': {'자산총계':'assets','부채총계':'debt','자본총계':'equity','유동자산':'current',
           '유동부채':'short','현금및현금성자산':'cash'},
    'is': {'수익':'sales','매출액':'sales','수익(매출액)':'sales','영업수익':'sales','매출':'sales',
           '영업이익':'profit','영업이익(손실)':'profit','영업손익':'profit'},
    'cf': {'영업활동현금흐름':'cfo','영업활동으로인한현금흐름':'cfo','영업활동순현금흐름':'cfo'}
}


def compact(s):
    return re.sub(r'\s+', '', s)


def parse_tables(doc, end):
    values = {}
    section = None
    for table in doc.select('table'):
        title = compact(table.get_text())
        unit = re.search(r'단위[:：](백만원|천원|억원|원)',title)
        if unit and unit.start()<240 and any(s in title[:45] for s in ('재무상태표','손익계산서','자본변동표','현금흐름표')):
            section = None
            factor = UNITS[unit[1]]
            dates = re.findall(r'(\d{4})[.년/-](\d{1,2})[.월/-](\d{1,2})',title)
            if not any(f'{y}-{int(m):02}-{int(d):02}'==end for y,m,d in dates):
                continue
            for label,key in [('재무상태표','bs'),('손익계산서','is'),('현금흐름표','cf')]:
                if label in title:
                    section = key
                    break
            continue
        if not section:
            continue
        for tr in table.select('tr'):
            cells = [compact(c.get_text()) for c in tr.find_all('td')]
            if len(cells)<2:
                continue
            cells[0] = re.sub(r'\((?:주석?|참조)\d[\d,~.·및-]*\)$','',cells[0])
            key = FIELDS[section].get(re.sub(r'^[IVXⅠ-Ⅹ0-9]+[.、]', '', cells[0]))
            if not key or key in values:
                continue
            pos = 2 if section=='is' and '누적' in title and len(cells)>=5 else 1
            raw = cells[pos].replace(',','')
            if re.fullmatch(r'-?\d+|\(\d+\)',raw):
                values[key] = int(raw.replace('(','-').replace(')','')) * factor
                if key=='assets':
                    tolerance=factor
        section = None
    if not {'assets','debt','equity'} <= values.keys() or abs(values['assets']-values['debt']-values['equity'])>tolerance:
        return None
    def ratio(a,b):
        if a in values and values.get(b,0)>0:
            return round(100*values[a]/values[b],2)
    return dict(amounts={k:v/1e8 for k,v in values.items()}, leverage=ratio('debt','equity'),
                liquidity=ratio('current','short'),margin=ratio('profit','sales'))


def lookup(client, name, identity, today):
    name = re.sub(r'주식회사|\(주\)|㈜','',name).strip()
    def html(response):
        response.raise_for_status()
        return BeautifulSoup(response.content,'html.parser')
    result = html(client.post(OPEN+'/cmm/searchCorpExtA.do',data=dict(textCrpNm=name,pageIndex=1,recordCountPerPage=100)))
    hits = sorted(result.select('a[id^=r_]'),key=lambda a: compact(a.get_text()).upper()!=compact(name).upper())
    for hit in hits[:3]:
        corp = hit['id'][2:]
        if not re.fullmatch(r'\d{8}',corp):
            continue
        profile = html(client.get(DART+'/dsae001/selectPopup.ax',params={'selectKey':corp}))
        m = re.search(r'법인등록번호\s*(\d{6})-?(\d{7})',profile.get_text(' ',strip=True))
        if m and hashlib.sha256((m[1]+m[2]).encode()).hexdigest()==identity:
            break
    else:
        return None
    periods = [(date(y,m,monthrange(y,m)[1]),code) for y in [today.year,today.year-1]
               for m,code in [(12,'11011'),(9,'11014'),(6,'11012'),(3,'11013')]
               if date(y,m,monthrange(y,m)[1])<today]
    for end,code in periods[:4]:
        for toc in ['0','5']:
            page = html(client.post(OPEN+'/disclosureinfo/fnltt/singl/list.do',data=dict(
                textCrpNm=name,textCrpCik=corp,selectYear=str(end.year),reportCode=code,selectToc=toc)))
            frame = page.find('iframe')
            if not frame:
                continue
            url = frame.get('src','')
            parts = urlsplit(url)
            receipt = parse_qs(parts.query).get('rcpNo',[''])[0]
            if (parts.scheme!='https' or parts.netloc!='dart.fss.or.kr' or parts.path.lstrip('/')!='report/viewer.do'
                    or not re.fullmatch(r'\d{14}',receipt)):
                continue
            doc = html(client.get(url))
            data = parse_tables(doc,end.isoformat())
            if data:
                return dict(**data,corp=corp,receipt=receipt,end=end.isoformat(),checked=today.isoformat(),
                            scope='연결' if '연결재무상태표' in compact(doc.get_text()) else '개별·별도')


@lru_cache(maxsize=512)
def financials(name, identity, today):
    file = Path(__file__).with_name('dart_verified.json')
    saved = json.loads(file.read_text('utf8')).get(identity) if file.exists() else None
    if saved and (saved['checked']==today.isoformat() or (today-date.fromisoformat(saved['checked'])).days in (1,2) and os.getenv('VERCEL')):
        return saved
    try:
        with httpx.Client(timeout=4) as client:
            live = lookup(client,name,identity,today)
            if live and (not saved or live['end']>=saved['end']):
                return live
    except (httpx.HTTPError,ValueError) as exc:
        print('OpenDART lookup',type(exc).__name__,getattr(getattr(exc,'response',None),'status_code',None))
    return saved


def analyze(feed, isin):
    rows = feed['rows']
    bond = next((r for r in rows if r['isin']==isin),None)
    if not bond or not bond.get('issuer_id'):
        return {'missing':True}
    identity = bond['issuer_id']
    asof = date.fromisoformat(feed['day'])
    def after(n):
        y,m = divmod(asof.month-1+n,12)
        return date(asof.year+y,m+1,min(asof.day,monthrange(asof.year+y,m+1)[1])).isoformat()
    bounds = [after(n) for n in [3,6,12,24]]
    totals = [0]*5
    issues = sorted((r for r in rows if r.get('issuer_id')==identity and r['paid']<=feed['day']<r['maturity']),
                    key=lambda r:r['maturity'])
    for r in issues:
        totals[sum(limit<r['maturity'] for limit in bounds)] += int(r['amount'])
    return dict(day=feed['day'],issuer=bond['issuer'],count=len(issues),buckets=[v/1e8 for v in totals],
                year=sum(totals[:3])/1e8,total=sum(totals)/1e8,
                next=[dict(name=r['name'],date=r['maturity'],value=int(r['amount'])/1e8) for r in issues[:6]],
                report=financials(bond['issuer'],identity,datetime.now(KST).date()))
