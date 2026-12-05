"""Rebuild public snapshots exclusively from two official, keyless source families."""
from datetime import datetime,date,timezone,timedelta
import csv,json,re,sys,hashlib,argparse
from pathlib import Path
from io import StringIO
import httpx
from bs4 import BeautifulSoup
import holidays
from dateutil.easter import easter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'site'))
from engine.curves import bootstrap
KR='https://kasp.krx.co.kr/ktbasp/ktb/ktb40203'
US='https://home.treasury.gov/resource-center/data-chart-center/interest-rates/'
TENORS={'1 Mo':1,'1.5 Month':1.5,'2 Mo':2,'3 Mo':3,'4 Mo':4,'6 Mo':6,'1 Yr':12,'2 Yr':24,'3 Yr':36,'5 Yr':60,'7 Yr':84,'10 Yr':120,'20 Yr':240,'30 Yr':360}
def main(end):
    start=end.replace(month=1,day=1)
    evidence=[]
    def get(url,**kwargs):
        if url.startswith(KR) and sys.platform=='win32':
            import tempfile,subprocess,os
            from urllib.parse import urlencode
            url=url+('?'+urlencode(kwargs['params']) if 'params' in kwargs else '')
            with tempfile.TemporaryDirectory() as temp:
                target=Path(temp)/'table.html'
                subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',
                    "Invoke-WebRequest -UseBasicParsing -Uri $env:FIT_PUBLIC_URL -OutFile $env:FIT_TABLE_FILE -ErrorAction Stop"],
                    env={**os.environ,'FIT_PUBLIC_URL':url,'FIT_TABLE_FILE':str(target)},check=True)
                body=target.read_bytes()
        else:
            r=httpx.get(url,timeout=55,follow_redirects=True,**kwargs);r.raise_for_status();url=str(r.url);body=r.content
        evidence.append({'url':url,'sha256':hashlib.sha256(body).hexdigest()})
        return body
    us={}
    for path in [f'daily-treasury-rate-archives/par-yield-curve-rates-{end.year}.csv','current-month/par-yield-curve/csv/current-month.csv']:
        rows=csv.DictReader(StringIO(get(US+path).decode('utf-8-sig')))
        if not {'Date','10 Yr','6 Mo'}.issubset(rows.fieldnames):raise ValueError('Treasury schema changed')
        for row in rows:
            stamp=row['Date']
            d=datetime.strptime(stamp,'%m/%d/%Y' if len(stamp.split('/')[-1])==4 else '%m/%d/%y').date()
            if start<=d<=end:
                q={str(m):float(row[k]) for k,m in TENORS.items() if row.get(k,'').strip() not in ('','N/A')}
                us[str(d)]=q
    kr={}
    headers=BeautifulSoup(get(KR+'.jsp'),'html.parser')
    labels=[x.get_text(strip=True) for x in headers.select('th[colspan="2"]')]
    expected=['국고지표3년','국고지표5년','국고지표10년','국고지표20년','국고지표30년','지표물가(10년)']
    if labels[-6:]!=expected:raise ValueError('KR nominal/inflation headers changed: '+str(labels))
    cursor=start
    while cursor<=end:
        stop=min(end,cursor+timedelta(days=89))
        body=get(KR+'_table.jsp',params={'fr_work_dt':cursor.strftime('%Y%m%d'),'to_work_dt':stop.strftime('%Y%m%d'),'date_sch_type':'dd'})
        table=BeautifulSoup(body,'html.parser')
        found=0
        for tr in table.select('tr'):
            cells=[td.get_text(strip=True) for td in tr.select('td')]
            if not cells or not re.fullmatch(r'\d{4}/\d{2}/\d{2}',cells[0]):continue
            d=date.fromisoformat(cells[0].replace('/','-'))
            if not cursor<=d<=stop or len(cells)!=13:raise ValueError('KR source date/column mismatch')
            q={str(m):float(cells[1+2*i]) for i,m in enumerate([36,60,120,240,360]) if cells[1+2*i] not in ('','-')}
            if q:kr[str(d)]=q;found+=1
        if not found:raise ValueError('No verified KR data for requested range')
        cursor=stop+timedelta(days=1)
    if not kr or not us:raise ValueError('Empty market snapshot')
    zeros={}
    for d,row in us.items():
        c=bootstrap([(float(t)/12,r/100) for t,r in row.items()])
        zeros[d]=[c.times,c.logs]
    closed=set(holidays.country_holidays('US',years=[end.year-1,end.year,end.year+1]))
    closed.add(easter(end.year)-timedelta(days=2))
    result=dict(updated=datetime.now(timezone.utc).isoformat(),KR=dict(sorted(kr.items())),US=dict(sorted(us.items())),
                zeros=zeros,closed=sorted(str(d) for d in closed if d.year==end.year),sources=evidence)
    dest=ROOT/'site/data/markets.json';dest.parent.mkdir(parents=True,exist_ok=True)
    tmp=dest.with_suffix('.tmp');tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf-8');tmp.replace(dest)
    print('KR',len(kr),max(kr),'US',len(us),max(us))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--end',required=True,type=date.fromisoformat)
    main(parser.parse_args().end)
