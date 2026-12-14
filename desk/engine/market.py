from datetime import timedelta
import json
from pathlib import Path

# The browser bundle carries the same closures as the public market screen.
calendar = Path(__file__).resolve().parents[1] / 'holidays.json'
if calendar.exists():
    closures = json.loads(calendar.read_text(encoding='utf8'))
else:
    data = calendar.parents[1] / 'site/data/terminal.json'
    closures = json.loads(data.read_text(encoding='utf8'))['closures']
CLOSED = {market: set(closures[market]) for market in ('US', 'KR')}


def business_gap(start, end, market):
    day = start
    count = 0
    while day < end:
        day += timedelta(days=1)
        if day.weekday() < 5 and day.isoformat() not in CLOSED[market]:
            count += 1
    return count
