"""Rebuild the market chart's completed-year history from Treasury par-yield CSVs."""
import argparse
import csv
import hashlib
import json
from datetime import date, datetime, timezone
from decimal import Decimal
from io import StringIO
from pathlib import Path

import httpx
from source_contracts import TENORS

DEST = Path(__file__).with_name('treasury_reference.json')
START = date(2023, 12, 1)
ARCHIVES = 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rate-archives/'


def rebuild(only_new_year=False):
    end_year = datetime.now(timezone.utc).year - 1
    prior = json.loads(DEST.read_bytes()) if DEST.exists() else {}
    if only_new_year and prior.get('through_year') == end_year:
        return
    observations, sources = {}, []
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        for year in range(START.year, end_year + 1):
            url = f'{ARCHIVES}par-yield-curve-rates-{year}.csv'
            response = client.get(url)
            response.raise_for_status()
            rows = csv.DictReader(StringIO(response.content.decode('utf-8-sig')))
            if not {'Date','2 Yr','10 Yr','30 Yr'}.issubset(rows.fieldnames or ()):
                raise ValueError(f'Unexpected Treasury columns for {year}')
            ten_year_days = []
            for row in rows:
                stamp = row['Date']
                day = datetime.strptime(stamp, '%m/%d/%Y' if len(stamp.split('/')[-1]) == 4 else '%m/%d/%y').date()
                if day.year != year or day.isoformat() in observations:
                    raise ValueError(f'Invalid Treasury date {stamp}')
                rates = {}
                for column, months in TENORS.items():
                    raw = (row.get(column) or '').strip()
                    if raw not in ('','N/A'):
                        rate = Decimal(raw)
                        if not rate.is_finite():
                            raise ValueError(f'Invalid Treasury rate on {stamp}')
                        rates[str(months)] = float(rate)
                if '120' in rates:
                    ten_year_days.append(day)
                if day >= START and rates:
                    observations[day.isoformat()] = rates
            if len(set(ten_year_days)) < 240 or {d.month for d in ten_year_days} != set(range(1,13)):
                raise ValueError(f'Incomplete annual Treasury archive: {year}')
            sources.append(dict(url=url,sha256=hashlib.sha256(response.content).hexdigest()))
    if prior.get('observed',{}).keys() - observations.keys():
        raise ValueError('Published Treasury dates disappeared')
    if prior.get('sources') == sources and prior.get('observed') == observations:
        return
    data = dict(observed=dict(sorted(observations.items())),sources=sources,through_year=end_year,
                captured=datetime.now(timezone.utc).isoformat())
    tmp = DEST.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,separators=(',',':')),encoding='utf-8')
    tmp.replace(DEST)
    print(f'Treasury archive: {len(observations)} dates, {START} through {max(observations)}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--only-new-year',action='store_true')
    rebuild(parser.parse_args().only_new_year)
