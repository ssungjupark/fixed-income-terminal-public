"""Refresh matched prior periods and domestic bond rating disclosures for manual review."""
import json
import re
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
import httpx
from bs4 import BeautifulSoup
from issuer_credit import DART,OPEN,compact,parse_tables
from credit_risk import ratings


def main(no):
 return c.get(DART+'/dsaf001/main.do?rcpNo='+no).text


def tables(no):
 t=main(no)
 m=re.search(r'1\.\s*회사의\s*개요";',t)
 if not m:return []
 params=dict(re.findall(r"\['(\w+)'\]\s*=\s*"+'"([^"]+)"',t[m.end():m.end()+420]))
 soup=BeautifulSoup(c.get(DART+'/report/viewer.do',params={k:params[k] for k in ['rcpNo','dcmNo','eleId','offset','length','dtd']}).content,'html.parser')
 return [[[compact(td.get_text()) for td in tr.find_all(['th','td'])] for tr in tab.select('tr')] for tab in soup.select('table') if '평가' in tab.get_text()]


def report(name,corp,year,month,toc):
 code={3:'11013',6:'11012',9:'11014',12:'11011'}[month]
 res=c.post(OPEN+'/disclosureinfo/fnltt/singl/list.do',data=dict(textCrpNm=name,textCrpCik=corp,selectYear=str(year),reportCode=code,selectToc=toc))
 res.raise_for_status()
 frame=BeautifulSoup(res.content,'html.parser').find('iframe')
 if frame:
  u=frame.get('src','')
  parts=urlsplit(u)
  no=parse_qs(parts.query).get('rcpNo',[''])[0]
  if u.startswith(DART+'/') and parts.path.lstrip('/')=='report/viewer.do' and re.fullmatch(r'\d{14}',no):
   return no,u
 return None,None


def refresh():
 root=Path(__file__).parent
 path=root/'credit_history.json'
 data=json.loads(path.read_text('utf8'))
 names={x['issuer_id']:x['issuer'] for x in json.loads((root/'issue_snapshot.json').read_text('utf8'))['rows']}
 errors=0
 for key,r in json.loads((root/'dart_verified.json').read_text('utf8')).items():
  if key not in names:continue
  row=data.setdefault(key,dict(series=[],receipt=None,prior=None))
  end=date.fromisoformat(r['end'])
  toc='0' if r['scope']=='연결' else '5'
  try:
   time.sleep(.4)
   if not row['prior'] or row['prior']['end']!=str(end.year-1)+r['end'][4:]:
    no,u=report(names[key],r['corp'],end.year-1,end.month,toc)
    if no:
     doc=BeautifulSoup(c.get(u).content,'html.parser')
     scope='연결' if '연결재무상태표' in compact(doc.get_text()) else '개별·별도'
     prev=str(end.year-1)+r['end'][4:]
     v=parse_tables(doc,prev)
     if v and scope==r['scope']:row['prior']=dict(**v,end=prev,scope=scope,receipt=no)
   for y,m in [(end.year,end.month),(end.year,6) if end.month>=6 else (end.year-1,12),(end.year-1,12)]:
    no,_=report(names[key],r['corp'],y,m,toc)
    if not no:continue
    if row['receipt'] and no[:8]<=row['receipt'][:8]:break
    series=ratings([(no,tables(no))])
    if series:
     row.update(series=series,receipt=no)
     break
   errors=0
  except (httpx.HTTPError,KeyError,ValueError):
   errors+=1
   if errors>=3:raise SystemExit('OpenDART unavailable')
 path.write_text(json.dumps(data,ensure_ascii=False,indent=1)+'\n','utf8')


if __name__=='__main__':
 with httpx.Client(timeout=6) as c:
  refresh()
