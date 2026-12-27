"""Atomic paper spread tickets. No raw quote payloads in saved tickets."""
from datetime import datetime,timezone
from hashlib import sha256
import json
from uuid import uuid4
from services.db import connect
from services.portfolios import book

SCHEMA="""CREATE TABLE IF NOT EXISTS rv_ticket (
 id uuid PRIMARY KEY, portfolio_id uuid NOT NULL REFERENCES portfolio(id),
 identity_key text NOT NULL UNIQUE, payload text NOT NULL
)"""


def read_all():
    with connect() as conn:
        conn.execute(SCHEMA)
        rows=conn.execute("""SELECT t.payload FROM rv_ticket t JOIN portfolio b
            ON t.portfolio_id=b.id WHERE b.owner_name='local'""").fetchall()
        return sorted([json.loads(r['payload']) for r in rows],key=lambda r:r['updated'],reverse=True)


def digest(data):
    return sha256(json.dumps(data,default=str,sort_keys=True,allow_nan=False).encode()).hexdigest()


def calculate(p,left,right):
    from engine.rv import fill,mark,business_gap
    req=p.paper
    l,r=left['points'],right['points']
    common=sorted(l.keys() & r.keys())
    signal=req.signal
    if signal not in common or any(x[signal]['gap'] is None or int(x[signal]['volume'])<p.volume for x in (l,r)):
        raise ValueError('신호일의 곡선 또는 거래량이 부족합니다.')
    entry=next((d for d in common if business_gap(signal,d,'KR')>=2),None)
    if not entry or business_gap(signal,entry,'KR')>5:
        raise ValueError('신호 2~5영업일 후의 공통 거래가 필요합니다.')
    close=None
    if req.exit_signal:
        if req.exit_signal not in common or req.exit_signal<entry:
            raise ValueError('진입 체결일부터 청산 신호를 지정하세요.')
        close=next((d for d in common if business_gap(req.exit_signal,d,'KR')>=2),None)
        if not close:
            raise ValueError('청산 신호 2영업일 후의 공통 시세가 필요합니다.')
    if req.mark_day and (req.mark_day not in common or req.mark_day<entry):
        raise ValueError('평가 가능한 공통 거래일을 선택하세요.')
    t=fill(signal,left,right,entry,p,req.gross)
    basis=digest([left['isin'],right['isin'],t['entry'],t['start'],t['legs']])
    rows=[]
    prior=0
    for d in common:
        if d<entry or close and d>close or not close and req.mark_day and d>req.mark_day:
            continue
        stats=mark(t,d,l[d],r[d],d==close,p)
        rows.append(dict(day=d,settle=l[d]['settle'],daily=stats['pnl']-prior,
                         event='청산' if d==close else '진입' if d==entry else '평가',**stats))
        prior=stats['pnl']
    prices=dict(buy=t.pop('long_price'),sell=t.pop('short_price'),
                unwind=l[close]['price'] if close else None,cover=r[close]['price'] if close else None)
    t.pop('legs')
    return dict(**t,basis=basis,rows=rows,closed=close,exit_signal=req.exit_signal),prices


def execute(p,universe):
    req=p.paper
    if p.a not in universe or p.b not in universe:
        raise ValueError('선택한 두 종목의 시세를 확인하세요.')
    long,short=(p.a,p.b) if req.side==1 else (p.b,p.a)
    trade,prices=calculate(p,universe[long],universe[short])
    settings=p.model_dump(mode='json',exclude={'paper'})
    order=req.model_dump(mode='json',include={'signal','side','gross','book_id'})
    record=json.loads(json.dumps(dict(settings=settings,order=order,**trade),default=str,allow_nan=False))
    token=digest(record)
    with connect() as conn:
        conn.execute(SCHEMA)
        portfolio=book(conn,req.book_id,True)
        if portfolio['namespace']!='actual' or portfolio['base_ccy']!='KRW':
            raise ValueError('실종목 원화 모의 장부를 선택하세요.')
        record['book_name']=portfolio['name']
        old=None
        if req.ticket:
            row=conn.execute('SELECT payload FROM rv_ticket WHERE id=? AND portfolio_id=?',
                             (req.ticket,req.book_id)).fetchone()
            if not row:
                raise ValueError('저장된 거래가 없습니다.')
            old=json.loads(row['payload'])
            if old['closed'] or old['version']!=req.version:
                raise ValueError('이미 청산되었거나 변경된 거래입니다. 장부를 다시 여세요.')
            if (old['order']!=order or old['basis']!=record['basis'] or
                    dict(old['settings'],end=settings['end'])!=settings):
                raise ValueError('원래 진입 조건 또는 원천 체결값이 달라졌습니다.')
            locked=old['rows']
            if req.exit_signal and str(req.exit_signal)<locked[-1]['day']:
                raise ValueError('저장된 평가일 이전으로 소급 청산할 수 없습니다.')
            if record['rows'][:len(locked)]!=locked:
                raise ValueError('저장된 평가 내역과 일치하지 않습니다. 기준일과 시세를 확인하세요.')
        elif req.exit_signal:
            raise ValueError('먼저 진입을 확정하세요.')
        if req.commit:
            if req.token!=token:
                raise ValueError('시세 또는 주문이 변경되었습니다. 다시 미리 보세요.')
            record.update(id=str(req.ticket or uuid4()),version=req.version+1 if old else 1,
                          updated=datetime.now(timezone.utc).isoformat())
            if old:
                conn.execute('UPDATE rv_ticket SET payload=? WHERE id=?',(json.dumps(record),req.ticket))
            else:
                # Opening locks just the first mark. Later marks are explicit.
                record['rows']=record['rows'][:1]
                key=digest([req.book_id,p.market,long,short,trade['entry']])
                if conn.execute('SELECT id FROM rv_ticket WHERE identity_key=?',(key,)).fetchone():
                    raise ValueError('해당 장부에 동일 방향·체결일의 페어가 이미 있습니다.')
                conn.execute('INSERT INTO rv_ticket VALUES (?,?,?,?)',
                             (record['id'],req.book_id,key,json.dumps(record)))
    return dict(record=record,prices=prices,token=token)
