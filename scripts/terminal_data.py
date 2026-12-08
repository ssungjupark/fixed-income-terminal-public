"""Build the public Market Overview from attributable official observations."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

import httpx
from bs4 import BeautifulSoup
from market_model import business_gap, change, closures

ROOT = Path(__file__).resolve().parents[1] / 'site' / 'data'
BOK = 'https://www.bok.or.kr/portal/singl/baseRate/list.do?menuNo=200761'
NY = 'https://markets.newyorkfed.org/api/rates/'
KR = 'https://www.data.go.kr/data/15068004/fileData.do'
US = 'https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics'
NOTICE = ('© Federal Reserve Bank of New York. The SOFR and EFFR data is subject to the Terms of Use posted at newyorkfed.org. '
          'The New York Fed is not responsible for publication of the SOFR and EFFR data by Fixed Income Terminal, '
          'does not sanction or endorse any particular republication, and has no liability for your use.')
CALENDARS = [
    ['KR','금융통화위원회 일정','https://www.bok.or.kr/portal/main/contents.do?menuNo=200755'],
    ['KR','한국은행 통계 공표일정','https://www.bok.or.kr/portal/stats/statsPublictSchdul/listKnd.do?menuNo=200776'],
    ['US','FOMC 회의 일정','https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm'],
    ['US','CPI · 고용 발표일정','https://www.bls.gov/schedule/news_release/'],
]

def get(url):
    result=httpx.get(url,timeout=30,follow_redirects=True)
    result.raise_for_status()
    return result.content

def build():
    data=json.loads((ROOT/'markets.json').read_text(encoding='utf-8'))
    dest=ROOT/'terminal.json'
    saved=json.loads(dest.read_text(encoding='utf-8')) if dest.exists() else {}
    now=datetime.now(timezone.utc)
    today=now.astimezone(timezone(timedelta(hours=9))).date()
    series={}
    def add(key,name,market,source,kind,months,url,points,collected):
        if not points: raise ValueError('Missing '+key)
        previous=saved.get('series',{}).get(key,{})
        prior={p[0]:p for p in previous.get('points',[])}
        # Preserve the first public capture timestamp of each unchanged observation.
        history=[]; output=[]
        for stamp,(pct,effective) in sorted(points.items()):
            day=date.fromisoformat(stamp)
            pct=Decimal(str(pct))
            row=dict(obs_date=day,value=pct/100,market=market)
            deltas=[]
            for kind_id in ('d1','w1','m1','ytd'):
                c=change(row,history,kind_id)
                deltas.append([str(c['baseline_date']),str(c['bp']),str(c['baseline_value'])] if c['bp'] is not None else None)
            old=prior.get(stamp)
            captured=old[3] if old and Decimal(old[1])==pct and effective==old[2] else collected
            output.append([stamp,str(pct),effective,captured,deltas,str(row['value'])])
            history.append(row)
        series[key]=dict(name=name,market=market,source=source,kind=kind,months=months,url=url,points=output)
    reference=json.loads(Path(__file__).with_name('treasury_reference.json').read_text(encoding='utf-8'))
    data['US']={**reference['observed'],**data['US']}
    for market,source,url in [('KR','krx_public',KR),('US','treasury',US)]:
        for tenor in sorted({t for row in data[market].values() for t in row},key=float):
            if tenor=='1.5':continue
            m=int(tenor)
            key=f'KR_GOV{m//12}' if market=='KR' else f'US_T{m}'
            name=f'국고채({m//12}년)' if market=='KR' else '미 국채 '+(f'{m} Mo' if m<12 else f'{m//12} Yr')
            add(key,name,market,source,'benchmark_ytm' if market=='KR' else 'par_yield',m,url,
                {d:(row[tenor],d) for d,row in data[market].items() if tenor in row},data['market_updated'][market])
    for path,items in [('secured/sofr',[('US_SOFR','SOFR','overnight_secured','percentRate')]),
                       ('unsecured/effr',[('US_EFFR','EFFR','overnight_unsecured','percentRate'),
                                         ('US_TARGET_LOW','연준 목표 하한','policy_target_low','targetRateFrom'),
                                         ('US_TARGET_HIGH','연준 목표 상한','policy_target_high','targetRateTo')])]:
        url=NY+path+'/last/500.json'
        rows=json.loads(get(url))['refRates']
        for key,name,kind,field in items:
            points={p[0]:(p[1],p[2]) for p in saved.get('series',{}).get(key,{}).get('points',[])}
            points.update({r['effectiveDate']:(r[field],r['effectiveDate']) for r in rows if r.get(field) is not None})
            add(key,name,'US','nyfed',kind,0,url,points,now.isoformat())
    body=BeautifulSoup(get(BOK),'html.parser')
    decisions={}
    for tr in body.select('table tr'):
        cells=[x.get_text(strip=True) for x in tr.select('td')]
        if len(cells)!=3 or not re.fullmatch(r'20\d\d',cells[0]):continue
        month_day=re.findall(r'\d+',cells[1])
        if len(month_day)==2:
            decisions[date(int(cells[0]),*map(int,month_day))]=Decimal(cells[2])
    if not decisions:raise ValueError('BOK decision table changed')
    points={}
    start=min(date.fromisoformat(min(data['KR'])),date(2024,1,3))
    effective=max(d for d in decisions if d<=start)
    for n in range((today-start).days+1):
        d=start+timedelta(days=n)
        if d in decisions:effective=d
        points[str(d)]=(decisions[effective],str(effective))
    add('KR_POLICY','한국은행 기준금리','KR','bok','policy_rate',0,BOK,points,now.isoformat())
    spreads={}
    for ident,name,left,right in [('US_10_2','미국 10년 − 2년','US_T120','US_T24'),('KR_10_3_D','한국 10년 − 3년 · 일별','KR_GOV10','KR_GOV3')]:
        l,r=series[left],series[right]
        rhs={p[0]:Decimal(p[1]) for p in r['points']}
        points={p[0]:(Decimal(p[1])-rhs[p[0]],p[0]) for p in l['points'] if p[0] in rhs}
        add(ident,name,l['market'],l['source'],'spread',0,l['url'],points,data['market_updated'][l['market']])
        spreads[ident]={**series.pop(ident),'legs':[left,right]}
    result=dict(series=series,spreads=spreads,events=CALENDARS,notice=NOTICE,
                closures={m:sorted({str(d) for y in range(start.year,today.year+2) for d in closures(m,y)}) for m in ('KR','US')})
    version=sha256(json.dumps(result,sort_keys=True).encode()).hexdigest()
    if saved.get('version')==version:return
    result.update(version=version,updated=now.isoformat())
    tmp=dest.with_suffix('.tmp')
    tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    tmp.replace(dest)
    print(len(series),'market series;',len(spreads),'spreads;',dest.stat().st_size,'bytes')

if __name__=='__main__':
    build()
