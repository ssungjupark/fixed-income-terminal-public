from datetime import date
from pathlib import Path
import json
import re

SCALE = 'AAA AA+ AA AA- A+ A A- BBB+ BBB BBB- BB+ BB BB- B+ B B- CCC CC C D'.split()
AGENCIES = {'한국신용평가':'한신평','한국기업평가':'한기평','NICE신용평가':'NICE','나이스신용평가':'NICE','한신평':'한신평','한기평':'한기평'}


def ratings(history):
    events = {}
    for no, tables in history:
        for table in tables:
            if not table or '평가' not in ''.join(table[0]):
                continue
            for row in table:
                if len(row)<4 or row[1] not in ('회사채','무보증회사채','무보증사채'):
                    continue
                raw,_,rating,agency = row[:4]
                match = re.fullmatch(r'(\d{2}|\d{4})[./-](\d{1,2})[./-](\d{1,2})\.?',raw)
                if not match:
                    continue
                y,m,d = map(int,match.groups())
                try:
                    when = date(y+2000 if y<100 else y,m,d)
                except ValueError:
                    continue
                if when>date.fromisoformat(no[:8]) or when.year<2020:
                    continue
                grade = re.fullmatch(r'([ABC]+[+-]?|D)(?:\((?:안정적|긍정적|부정적|Stable|Positive|Negative)\))?',rating,re.I)
                if not grade or grade[1] not in SCALE:
                    continue
                agency = agency.replace('㈜','').replace('(주)','').replace('Nice','NICE')
                agencies = {v for k,v in AGENCIES.items() if k in agency}
                if len(agencies)!=1:
                    continue
                name = agencies.pop()
                events.setdefault(name,{}).setdefault(when.isoformat(),set()).add(grade[1])
    output=[]
    for name,days in sorted(events.items()):
        if any(len(g)!=1 for g in days.values()):
            continue
        points=[]
        for day,gs in sorted(days.items()):
            grade = next(iter(gs))
            delta = SCALE.index(points[-1]['grade'])-SCALE.index(grade) if points else None
            points.append(dict(day=day,grade=grade,delta=delta))
        output.append(dict(agency=name,points=points))
    return output

def monitor(feed):
    base = Path(__file__).parent
    history = json.loads((base/'credit_history.json').read_text('utf8'))
    reports = json.loads((base/'dart_verified.json').read_text('utf8'))
    by_key = {}
    for row in feed['rows']:
        key = row.get('issuer_id')
        if key in reports and row['paid']<=feed['day']<row['maturity']:
            by_key.setdefault(key,[]).append(row)
    results = []
    for key,rows in by_key.items():
        report = reports[key]
        old = history.get(key,{})
        prior = old.get('prior')
        end = date.fromisoformat(report['end'])
        if not prior or prior['scope']!=report['scope'] or prior['end']!=f'{end.year-1}{report["end"][4:]}':
            prior = None
        flags = []
        metrics = []
        for k,label,threshold in [('leverage','부채비율',20),('liquidity','유동비율',-20),('margin','영업이익률',-2)]:
            now = report.get(k)
            before = prior.get(k) if prior else None
            change = round(now-before,2) if before is not None and now is not None else None
            alert = change is not None and (change>=threshold if threshold>0 else change<=threshold)
            metrics.append(dict(label=label,now=now,before=before,change=change,alert=alert))
            if alert:
                flags.append(label+(' 상승' if threshold>0 else ' 하락'))
        def flow(r):
            return r['amounts'].get('cfo') if r else None
        if flow(report) is not None and flow(prior) is not None and flow(prior)>=0>flow(report):
            flags.append('영업현금흐름 음전')
        day=date.fromisoformat(feed['day'])
        deadline=f'{day.year+1}{feed["day"][4:]}'
        total=sum(int(r['amount']) for r in rows)
        due=sum(int(r['amount']) for r in rows if r['maturity']<=deadline)
        cash=report['amounts'].get('cash')
        pressure=[]
        if due*2>=total:
            pressure.append('만기 집중')
        if cash is not None and due>cash*1e8:
            pressure.append('현금 초과')
        series=old.get('series',[])
        changes=[]
        for s in series:
            for a,b in zip(s['points'],s['points'][1:]):
                if b['delta']:
                    changes.append(dict(agency=s['agency'],day=b['day'],previous=a['grade'],grade=b['grade'],delta=b['delta']))
        changes.sort(key=lambda e:e['day'],reverse=True)
        results.append(dict(key=key,name=rows[0]['issuer'],isin=rows[0]['isin'],series=series,changes=changes,
            receipt=old.get('receipt'),flags=flags,metrics=metrics,pressure=pressure,
            due=due/1e8,total=total/1e8,share=round(100*due/total,2),cash=cash,
            cfo=flow(report),previousFlow=flow(prior),end=report['end'],scope=report['scope'],
            checked=report['checked'],current=report['receipt'],prior=prior['receipt'] if prior else None))
    results.sort(key=lambda x:(not any(c['delta']<0 for c in x['changes']),-len(x['flags']),-x['due']))
    return dict(day=feed['day'],rows=results)
