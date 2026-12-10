"""Capture only official daily ECOS rates for the noncommercial market page."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import time

import httpx

DEST = Path(__file__).with_name('ecos_rates.json')
START = date(2023, 12, 1)
SEOUL = timezone(timedelta(hours=9))
from source_contracts import ITEMS

def collect():
    key=os.environ.get('ECOS_API_KEY')
    if not key: raise SystemExit('ECOS_API_KEY is required')
    saved=json.loads(DEST.read_text(encoding='utf-8')) if DEST.exists() else {}
    now=datetime.now(timezone.utc)
    end=now.astimezone(SEOUL).date()
    series={}
    with httpx.Client(timeout=35) as client:
        for ident,table,code,name,kind,months in ITEMS:
            prior=saved.get('series',{}).get(ident,{}).get('rates',{})
            start=max(START,date.fromisoformat(max(prior))-timedelta(days=35)) if prior else START
            rates={}; total=None
            while total is None or len(rates)<total:
                offset=len(rates)+1
                route=f'{offset}/{offset+499}/{table}/D/{start:%Y%m%d}/{end:%Y%m%d}/{code}'
                time.sleep(1)
                try:
                    resp=client.get(f'https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/{route}')
                    resp.raise_for_status()
                    payload=resp.json()['StatisticSearch']
                except (httpx.HTTPError,ValueError,KeyError):
                    raise SystemExit('ECOS request failed for '+ident) from None
                count=int(payload['list_total_count'])
                rows=payload['row']
                if (total is not None and count!=total) or len(rows)!=min(500,count-offset+1) or not rows:
                    raise ValueError('Incomplete ECOS page '+ident)
                total=count
                for r in rows:
                    if (r['STAT_CODE'],r['ITEM_CODE1'],r['ITEM_NAME1'])!=(table,code,name) or r['UNIT_NAME'] not in ('연%','%'):
                        raise ValueError('ECOS metadata changed '+ident)
                    day=datetime.strptime(r['TIME'],'%Y%m%d').date()
                    pct=Decimal(r['DATA_VALUE'])
                    if not start<=day<=end or str(day) in rates or not pct.is_finite():
                        raise ValueError('Invalid rate or date '+ident)
                    rates[str(day)]=str(pct)
            if any(d not in rates for d in prior if d>=str(start)):
                raise ValueError('Existing observations missing '+ident)
            series[ident]=dict(name=name,kind=kind,months=months,table=table,code=code,rates={**prior,**rates})
    if series==saved.get('series'):return
    result=dict(source='한국은행 ECOS · 722Y001 / 817Y002',use='출처표시 · 무료 비상업 연구용',captured=now.isoformat(),series=series)
    tmp=DEST.with_suffix('.tmp')
    tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    tmp.replace(DEST)
    print('ECOS',len(series),'series,',sum(len(s['rates']) for s in series.values()),'observations')

if __name__=='__main__':collect()
