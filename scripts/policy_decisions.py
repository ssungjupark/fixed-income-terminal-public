"""Policy decisions have release and effective dates distinct from overnight fixings."""
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup

FED = 'https://www.federalreserve.gov'
RSS = FED + '/feeds/press_monetary.xml'
BOK = 'https://www.bok.or.kr/portal/singl/baseRate/list.do?menuNo=200643'
NUM = r'(?:\d+(?:[- ]\d+/\d+|/\d+|\.\d+)?)'


def percent(text):
    if '/' not in text:
        return Decimal(text)
    parts = re.split('[- ]', text)
    n, d = parts[-1].split('/')
    return (Decimal(parts[0]) if len(parts) == 2 else Decimal(0)) + Decimal(n) / Decimal(d)


def normalized(text):
    for symbol, fraction in [('¼','1/4'), ('½','1/2'), ('¾','3/4')]:
        text = re.sub(r'(\d)' + symbol, r'\1-' + fraction, text).replace(symbol, fraction)
    return ' '.join(text.split())


def fomc(fetch, now):
    releases = []
    for item in ET.fromstring(fetch(RSS)).findall('./channel/item'):
        url = item.findtext('link', '').strip()
        if (item.findtext('title','').strip() == 'Federal Reserve issues FOMC statement'
                and re.fullmatch(re.escape(FED) + r'/newsevents/pressreleases/monetary\d{8}[a-z]\.htm', url)):
            stamp = parsedate_to_datetime(item.findtext('pubDate')).astimezone(timezone.utc)
            if stamp <= now:
                releases.append((stamp, url))
    stamp, url = max(releases)
    page = BeautifulSoup(fetch(url), 'html.parser')
    sentence = next(normalized(p.get_text(' ',strip=True)) for p in page.select('p')
                    if 'target range for the federal funds rate' in normalized(p.get_text(' ',strip=True)).lower())
    bounds = re.search(r'target range for the federal funds rate[^.;]{0,100}?\b(?:to|at|of) ('+NUM+r') to ('+NUM+r') percent', sentence, re.I)
    if not bounds:
        raise ValueError('unrecognized FOMC range')
    low, high = map(percent, bounds.groups())
    if not low < high:
        raise ValueError('invalid FOMC range')
    move = re.search(r'\b(raise|increase|lower|reduce|cut) the target range for the federal funds rate by ('+NUM+r') percentage points?', sentence,re.I)
    bp = None
    if move:
        bp = percent(move[2]) * (100 if move[1].lower() in ('raise','increase') else -100)
    elif re.search(r'\b(?:maintain|keep) the target range',sentence,re.I):
        bp = Decimal(0)
    effective = None
    note = page.find('a',string=re.compile('Implementation Note',re.I))
    if note:
        href = urljoin(url,note.get('href',''))
        if re.fullmatch(re.escape(url[:-4]) + r'1\.htm',href):
            try:
                content = normalized(BeautifulSoup(fetch(href),'html.parser').get_text(' ',strip=True))
                match = re.search(r'Effective (\w+ \d{1,2}, \d{4}), the Federal Open Market Committee directs',content,re.I)
                if match:
                    effective = datetime.strptime(match[1],'%B %d, %Y').date().isoformat()
            except (OSError, ValueError):
                pass  # The published statement still establishes the announced range.
    return dict(low=str(low),high=str(high),bp=str(bp) if bp is not None else None,
                announced=stamp.isoformat(),effective=effective,url=url)


def bok(fetch, today):
    page = BeautifulSoup(fetch(BOK), 'html.parser')
    table = next(t for t in page.select('table') if '변경일자' in t.get_text() and '기준금리' in t.get_text())
    changes = {}
    for row in table.select('tr'):
        cells = [c.get_text(strip=True) for c in row.select('td')]
        if len(cells) != 3:
            continue
        md = re.fullmatch(r'(\d+)월\s*(\d+)일', cells[1])
        if md and cells[0].isdigit():
            day = date(int(cells[0]),int(md[1]),int(md[2]))
            if day <= today:
                changes[day] = Decimal(cells[2])
    current, prior = sorted(changes, reverse=True)[:2]
    return dict(low=str(changes[current]),high=None,bp=str((changes[current]-changes[prior])*100),
                announced=None,effective=current.isoformat(),url=BOK)
