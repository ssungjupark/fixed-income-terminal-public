"""Read recent official observations and return changes relative to a public archive."""
import csv
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from http.server import BaseHTTPRequestHandler
from io import StringIO
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

from scripts.market_model import change
from scripts.source_contracts import ITEMS, TENORS
from scripts.policy_decisions import bok, fomc

ROOT = Path(__file__).resolve().parents[1]
SEOUL = timezone(timedelta(hours=9))
TREASURY = 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/current-month/par-yield-curve/csv/current-month.csv'
NYFED = 'https://markets.newyorkfed.org/api/rates/'
ARCHIVE = 'https://raw.githubusercontent.com/ssungjupark/fixed-income-terminal-public/main/site/data/terminal.json'


def fetch(url):
    req = Request(url, headers={'User-Agent': 'Fixed-Income-Terminal/1.0', 'Accept': '*/*'})
    with urlopen(req, timeout=9) as resp:
        return resp.read()


@lru_cache(maxsize=1)
def bundled():
    return json.loads((ROOT / 'site/data/terminal.json').read_bytes())


@lru_cache(maxsize=2)
def archive(version):
    base = bundled()
    if base['version'] != version:
        base = json.loads(fetch(ARCHIVE))
    if base['version'] != version:
        raise ValueError('archive changed')
    return base


def ecos(table, base, today):
    key = os.environ['ECOS_API_KEY'].strip()
    items = {item[2]: item for item in ITEMS if item[1] == table}
    # Refresh the revision window, and bridge *every* day back to the oldest
    # series watermark if a scheduled snapshot has fallen behind.
    start = min(today - timedelta(days=12),
                *(date.fromisoformat(base['series'][item[0]]['points'][-1][0]) for item in items.values()))
    suffix = '/0101000' if table == '722Y001' else ''
    route = f'{table}/D/{start:%Y%m%d}/{today:%Y%m%d}{suffix}'
    rows, total = [], None
    while total is None or len(rows) < total:
        first = len(rows) + 1
        url = f'https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/{first}/{first+999}/{route}'
        page = json.loads(fetch(url))['StatisticSearch']
        count = int(page['list_total_count'])
        if count <= 0 or total not in (None,count) or len(page['row']) != min(1000,count-first+1):
            raise ValueError('incomplete ECOS response')
        total = count
        rows.extend(page['row'])
    rates = {}
    for row in rows:
        item = items.get(row['ITEM_CODE1'])
        if item is None:
            continue
        if (row['STAT_CODE'], row['ITEM_NAME1']) != (table, item[3]) or row['UNIT_NAME'] not in ('연%', '%'):
            raise ValueError('ECOS metadata')
        day = datetime.strptime(row['TIME'], '%Y%m%d').date()
        if not start <= day <= today:
            raise ValueError('ECOS date')
        points = rates.setdefault(item[0], {})
        if day.isoformat() in points:
            raise ValueError('duplicate ECOS observation')
        points[day.isoformat()] = Decimal(row['DATA_VALUE'])
    if len(rates) != len(items):
        raise ValueError('ECOS series missing')
    return rates


def treasury(today):
    rows = csv.DictReader(StringIO(fetch(TREASURY).decode('utf-8-sig')))
    rates = {}
    for row in rows:
        stamp = row['Date']
        day = datetime.strptime(stamp, '%m/%d/%Y' if len(stamp.split('/')[-1]) == 4 else '%m/%d/%y').date()
        if day > today:
            continue
        for label, months in TENORS.items():
            value = (row.get(label) or '').strip()
            if months != 1.5 and value not in ('', 'N/A'):
                rates.setdefault(f'US_T{months}', {})[day.isoformat()] = Decimal(value)
    return rates


def nyfed(path, today):
    fields = {'US_SOFR': 'percentRate'} if path == 'secured/sofr' else {
        'US_EFFR': 'percentRate', 'US_TARGET_LOW': 'targetRateFrom', 'US_TARGET_HIGH': 'targetRateTo'}
    rates = {}
    for row in json.loads(fetch(NYFED + path + '/last/10.json'), parse_float=Decimal)['refRates']:
        day = date.fromisoformat(row['effectiveDate'])
        if day <= today and row['type'].lower() == path.split('/')[1]:
            for ident, field in fields.items():
                if row.get(field) is not None:
                    rates.setdefault(ident, {})[day.isoformat()] = Decimal(str(row[field]))
    if len(rates) != len(fields):
        raise ValueError('NY Fed series missing')
    return rates


def tail(series, incoming, checked):
    old = {p[0]: p for p in series['points']}
    changed = [day for day, rate in incoming.items() if day not in old or Decimal(old[day][1]) != rate]
    if not changed:
        return []
    first = min(changed)
    history, output = [], []
    for day in sorted(old.keys() | incoming.keys()):
        prior = old.get(day)
        rate = incoming[day] if day in incoming else Decimal(prior[1])
        row = dict(obs_date=date.fromisoformat(day), value=rate / 100, market=series['market'])
        if day >= first:
            deltas = []
            for comparison in ('d1', 'w1', 'm1', 'ytd'):
                c = change(row, history, comparison)
                deltas.append([str(c['baseline_date']), str(c['bp']), str(c['baseline_value'])] if c['bp'] is not None else None)
            captured = prior[3] if prior and Decimal(prior[1]) == rate else checked
            point = [day, str(rate), day, captured, deltas, str(row['value'])]
            if series['kind'] == 'spread':
                point.append(str(rate * 100))
            output.append(point)
        history.append(row)
    return output


def collect(base):
    today = datetime.now(SEOUL).date()
    tasks = {'ECOS 시장금리': (ecos, '817Y002', base), 'ECOS 기준금리': (ecos, '722Y001', base),
             '미국 재무부': (treasury,), 'SOFR': (nyfed, 'secured/sofr'), 'EFFR': (nyfed, 'unsecured/effr')}
    statuses, rates = {}, {}
    policies = {}
    with ThreadPoolExecutor(max_workers=len(tasks)+2) as pool:
        policy_requests = {'US': pool.submit(fomc,fetch,datetime.now(timezone.utc)),
                           'KR': pool.submit(bok,fetch,today)}
        requests = {label: pool.submit(fn, *args, today) for label, (fn, *args) in tasks.items()}
        for label, future in requests.items():
            try:
                result = future.result()
                if not result or not all(v.is_finite() for points in result.values() for v in points.values()):
                    raise ValueError('empty or invalid source')
                statuses[label] = max(max(points) for points in result.values())
                rates.update(result)
            except Exception:
                # An ECOS exception may contain the credential-bearing request URL.
                statuses[label] = None
        for market, future in policy_requests.items():
            try:
                policies[market] = future.result()
            except Exception:
                policies[market] = None
    checked = datetime.now(timezone.utc).isoformat()
    series, spreads = {}, {}
    for ident, incoming in rates.items():
        result = tail(base['series'][ident], incoming, checked)
        if result:
            series[ident] = result
    for ident, spread in base['spreads'].items():
        left, right = spread['legs']
        if left not in series and right not in series:
            continue
        legs = []
        for leg in (left, right):
            values = {p[0]: Decimal(p[1]) for p in base['series'][leg]['points']}
            values.update(rates.get(leg, {}))
            legs.append(values)
        lhs, rhs = legs
        values = {d: lhs[d] - rhs[d] for d in lhs.keys() & rhs.keys()}
        result = tail(spread, values, checked)
        if result:
            spreads[ident] = result
    version = base['version']
    if series or spreads:
        version = sha256(json.dumps([version, series, spreads], sort_keys=True).encode()).hexdigest()
    return dict(base=base['version'], version=version, checked=checked, sources=statuses, policies=policies, series=series, spreads=spreads)


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        version = parse_qs(urlsplit(self.path).query).get('base', [''])[0]
        if not re.fullmatch('[0-9a-f]{64}', version):
            self.send_error(400)
            return
        try:
            base = archive(version)
        except Exception:
            self.send_error(409)
            return
        body = json.dumps(collect(base), separators=(',', ':')).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)
