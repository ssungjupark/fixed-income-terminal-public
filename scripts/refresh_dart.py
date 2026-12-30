"""Refresh verified public filings. Retain last checked values when unavailable."""
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import time
import httpx
from issuer_credit import lookup, KST

root = Path(__file__).parent


def refresh():
    path = root/'dart_verified.json'
    data = json.loads(path.read_text('utf8'))
    rows = json.loads((root/'issue_snapshot.json').read_text('utf8'))['rows']
    amounts = Counter()
    names = {}
    for row in rows:
        key = row.get('issuer_id')
        if key:
            amounts[key] += int(row['amount'])
            names[key] = row['issuer']
    today = datetime.now(KST).date()
    targets = list(dict.fromkeys([*data,*(k for k,_ in amounts.most_common(65)),
                                 *(k for k,v in names.items() if v in '농심 현대위아 신세계푸드 두산에너빌리티 카카오 풍산 한화시스템 효성중공업'.split())]))
    failures = checked = 0
    with httpx.Client(timeout=5) as client:
        for key in targets:
            if key not in names or data.get(key,{}).get('checked')==today.isoformat():
                continue
            time.sleep(.4)
            try:
                item = lookup(client,names[key],key,today)
                failures = 0
            except (httpx.HTTPError,ValueError):
                failures += 1
                if failures>=3:
                    break
                continue
            if item and item['end']>=data.get(key,{}).get('end',''):
                data[key] = item
                checked += 1
                if checked%10==0:
                    print('verified',checked,flush=True)
    if checked:
        path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n','utf8')
    print('updated',checked,'available',len(data))
    if failures>=3 and not checked:
        raise SystemExit('OpenDART unavailable')


if __name__=='__main__':
    refresh()
