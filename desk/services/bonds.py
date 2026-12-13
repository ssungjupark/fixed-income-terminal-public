"""Private term master: immutable term versions; benchmark yields are never quotes."""
from datetime import date, datetime, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import csv, io, json, re, uuid
from typing import Literal

from pydantic import Field

from services.contracts import StrictModel
from services.db import connect
from engine.bonds import Terms, evaluate

READ='FROM bond_terms b'
def search(namespace,query,currency,as_of,cutoff,offset,limit,asset_type='',min_coupon=None,max_coupon=None,maturity_from=None,maturity_to=None):
    with connect() as conn:
        entries=conn.execute('''SELECT b.* FROM bond_terms b JOIN (
                SELECT bond_id,MAX(version_id) AS version_id FROM bond_terms
                WHERE namespace=? AND available_at<=? GROUP BY bond_id
            ) visible ON visible.version_id=b.version_id''',(namespace,cutoff)).fetchall()
    query_key=''.join(query.casefold().split())
    def match(row):
        return (row['issue']<=as_of and (not currency or currency==row['currency'])
                and (not asset_type or asset_type==row['asset_type'])
                and (min_coupon is None or row['coupon_pct']>=min_coupon)
                and (max_coupon is None or row['coupon_pct']<=max_coupon)
                and (maturity_from is None or row['maturity']>=maturity_from)
                and (maturity_to is None or row['maturity']<=maturity_to)
                and any(query_key in ''.join(row[k].casefold().split()) for k in ('bond_id','issuer','name','asset_type')))
    filtered=sorted(filter(match,entries),key=lambda r:(r['maturity'],r['bond_id']))
    return dict(rows=filtered[offset:offset+limit],total=len(filtered),offset=offset,cutoff=cutoff,as_of=as_of)

def detail(bond_id,version_id=None):
    with connect() as conn:
        row=conn.execute('SELECT b.* '+READ+' WHERE bond_id=? AND (? IS NULL OR version_id=?) ORDER BY version_id DESC LIMIT 1',
                         (bond_id,version_id,version_id)).fetchone()
    if not row:raise LookupError()
    return row

class PriceInput(StrictModel):
    bond_id: str=Field(max_length=90)
    version_id: int=Field(gt=0)
    settlement: date
    input_kind: Literal['yield_pct','clean','dirty']
    value: float=Field(allow_inf_nan=False,ge=-1e7,le=1e7)
    face: float=Field(default=100,allow_inf_nan=False,ge=-1e18,le=1e18)
    shock_bp: float=Field(default=100,allow_inf_nan=False,ge=-10000,le=10000)

def analyze(payload):
    row=detail(payload.bond_id,payload.version_id)
    terms=Terms(row['issue'],row['accrual'],row['maturity'],float(row['coupon_pct']/100),
                row['frequency'],row['profile'],row['currency'])
    result=evaluate(terms,payload.settlement,payload.input_kind,payload.value,payload.face,payload.shock_bp)
    return dict(result,bond_id=row['bond_id'],version_id=row['version_id'],namespace=row['namespace'],
                source_id=row['source_id'],evidence_sha256=row['evidence_sha256'],input_kind=payload.input_kind,input_value=payload.value)
