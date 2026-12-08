"""Rate comparisons only. These observations are not valuation curves."""
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
import holidays
from dateutil.easter import easter

CALENDAR_VERSION = 'kr-public-us-bond-v1'

@lru_cache(maxsize=100)
def closures(market,year):
    h=holidays.country_holidays('KR' if market=='KR' else 'US',years=[year-1,year,year+1])
    days=set(h)
    if market=='US':days.add(easter(year)-timedelta(days=2))
    return days

def business_gap(start,end,market):
    d=start;count=0
    while d<end:
        d+=timedelta(days=1)
        if d.weekday()<5 and d not in closures(market,d.year):count+=1
    return count

def previous_month(d):
    year=d.year if d.month>1 else d.year-1; month=d.month-1 if d.month>1 else 12
    return date(year,month,min(d.day,monthrange(year,month)[1]))

def change(current,history,kind,frequency='daily'):
    d=current['obs_date'];market=current['market']
    targets={'d1':d-timedelta(days=1),'w1':d-timedelta(days=7),'m1':previous_month(d),'ytd':date(d.year-1,12,31)}
    target=targets[kind]
    if frequency=='monthly_end' and kind in ('d1','w1'):
        return {'bp':None,'reason':'월말 관측 · 일/주 비교 불가','target_date':target}
    if kind=='d1' and frequency!='monthly_end':
        while target.weekday()>=5 or target in closures(market,target.year):
            target-=timedelta(days=1)
    candidates=[r for r in history if r['obs_date']<=target and r['value'] is not None
                and (kind!='d1' or (r['obs_date'].weekday()<5 and r['obs_date'] not in closures(market,r['obs_date'].year)))]
    base=max(candidates,key=lambda r:r['obs_date'],default=None)
    if not base or business_gap(base['obs_date'],target,market)>5:
        return {'bp':None,'reason':'허용 공백 5영업일 내 비교값 없음','target_date':target}
    if current['value'] is None:
        return {'bp':None,'reason':'현재 관측 결측','target_date':target}
    return {'bp':(current['value']-base['value'])*Decimal(10000),'target_date':target,
       'current_date':d,'baseline_date':base['obs_date'],'current_value':current['value'],
       'baseline_value':base['value'],'baseline_observation_id':base.get('id'),
       'current_available_at':current.get('available_at'),'baseline_available_at':base.get('available_at')}
