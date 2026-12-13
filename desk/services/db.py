"""Per-browser SQLite workspace. Only the public market feed enters a snapshot."""
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from functools import lru_cache
import json
from pathlib import Path
import sqlite3
from uuid import UUID, uuid5, NAMESPACE_URL
import zlib

ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / 'workspace.sqlite'
Jsonb = json.dumps
for kind, converter in [('date', date.fromisoformat), ('instant', datetime.fromisoformat),
                        ('decimaltext', Decimal), ('jsonb', json.loads), ('uuid', UUID)]:
    sqlite3.register_converter(kind, lambda raw, fn=converter: fn(raw.decode()))
for kind in (date, Decimal, UUID):
    sqlite3.register_adapter(kind, str)
sqlite3.register_adapter(datetime, lambda value: value.astimezone(timezone.utc).isoformat())

def rows(cursor, values):
    return dict(zip((v[0] for v in cursor.description), values))

@contextmanager
def connect():
    db = sqlite3.connect(DATABASE, detect_types=sqlite3.PARSE_DECLTYPES)
    db.row_factory = rows
    db.execute('PRAGMA foreign_keys=ON')
    try:
        with db:
            yield db
    finally:
        db.close()

def create_workspace():
    with connect() as db:
        db.executescript("""
          CREATE TABLE bond_terms(version_id INTEGER PRIMARY KEY,bond_id TEXT,namespace TEXT,
            source_id TEXT,name TEXT,issuer TEXT,currency TEXT,asset_type TEXT,issue date,accrual date,
            maturity date,coupon_pct decimaltext,frequency INTEGER,profile TEXT,evidence_url TEXT,
            evidence_sha256 TEXT,available_at instant);
          CREATE TABLE curve_artifact(id TEXT PRIMARY KEY,kind TEXT,inputs jsonb);
          CREATE TABLE market_archive(version TEXT PRIMARY KEY,history BLOB);
          CREATE TABLE snapshot(id uuid PRIMARY KEY,as_of date,knowledge_cutoff instant,mode TEXT,
            namespace TEXT,version TEXT REFERENCES market_archive(version));
        """)
        db.executescript((ROOT / 'books.sql').read_text())
        for term in json.loads((ROOT / 'terms.json').read_text()):
            cols = list(term)
            db.execute(f"INSERT INTO bond_terms({','.join(cols)}) VALUES({','.join('?' for _ in cols)})",
                       tuple(term[k] for k in cols))

@lru_cache(maxsize=1)
def ktb_catalog():
    return json.loads((ROOT / 'ktb_terms.json').read_text(encoding='utf-8'))

def initialize():
    created = not DATABASE.exists()
    if created:
        create_workspace()
    with connect() as db:
        existing = {r['version_id']: r for r in db.execute(
            "SELECT version_id,bond_id,evidence_sha256 FROM bond_terms WHERE source_id='mofe_ktb_notice'")}
        pending = []
        for term in ktb_catalog():
            row = existing.get(term['version_id'])
            if row is None:
                pending.append(term)
            elif (row['bond_id'], row['evidence_sha256']) != (term['bond_id'], term['evidence_sha256']):
                raise ValueError('기존 국고채 조건 버전과 배포 자료가 일치하지 않습니다')
        if pending:
            cols = list(pending[0])
            db.executemany(f"INSERT INTO bond_terms({','.join(cols)}) VALUES({','.join('?' for _ in cols)})",
                           [tuple(t[k] for k in cols) for t in pending])
    return created or bool(pending)

def snapshot(payload, feed):
    if payload['mode'] != 'latest_revised':
        raise ValueError('공개 이력은 최신 개정 모드로 조회하세요')
    cutoff = datetime.fromisoformat(payload['knowledge_cutoff'])
    updated = datetime.fromisoformat(feed['updated'])
    if payload.get('market_snapshot') and (payload['market_snapshot'] != feed['version'] or cutoff < updated):
        raise ValueError('지정한 공개 스냅숏을 찾을 수 없습니다')
    cutoff = max(cutoff, updated)
    asof = date.fromisoformat(payload['as_of'])
    ident = uuid5(NAMESPACE_URL, f"{feed['version']}/{asof}/{cutoff.isoformat()}")
    with connect() as db:
        packed = zlib.compress(json.dumps(feed['markets'], separators=(',', ':')).encode())
        db.execute('INSERT OR IGNORE INTO market_archive VALUES(?,?)', (feed['version'], packed))
        db.execute("INSERT OR IGNORE INTO snapshot VALUES(?,?,?,'latest_revised','actual',?)",
                   (ident, asof, cutoff, feed['version']))
    return {'id':ident}

def snapshot_history(ident, market):
    with connect() as db:
        snap = db.execute('SELECT * FROM snapshot WHERE id=?',(ident,)).fetchone()
        if not snap:
            raise ValueError('이 브라우저에 저장된 커브가 없습니다. 최신 자료로 다시 조회하세요.')
        blob = db.execute('SELECT history FROM market_archive WHERE version=?',(snap['version'],)).fetchone()
    history = json.loads(zlib.decompress(blob['history']))[market]
    return {date.fromisoformat(d):sorted(points) for d,points in history.items() if d<=str(snap['as_of'])},snap
