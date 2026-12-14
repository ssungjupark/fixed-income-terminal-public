"""Session-only FSC secondary-market observations. Never persist quotes or infer their unit."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import re
from typing import Literal
from pydantic import Field
from engine.bonds import evaluate, cashflows
from engine.market import CLOSED, business_gap
from services.bonds import load_terms
from services.contracts import StrictModel


class TradeRequest(StrictModel):
    bond_id: str
    version_id: int = Field(gt=0)
    source: Literal['fsc', 'manual']
    market: Literal['KTS', '일반채권']
    start: date
    end: date
    holding_days: int = Field(ge=1, le=730)
    min_previous_volume: int = Field(ge=0, le=10**16)
    cost_bp: float = Field(ge=0, le=500, allow_inf_nan=False)
    basis: Literal['price', 'dirty', 'clean']
    rows: list[dict] = Field(max_length=5000)


def valid_isin(code):
    if not re.fullmatch(r'KR[0-9A-Z]{9}[0-9]', code):
        return False
    digits = ''.join(str(int(c, 36)) for c in code)
    return sum(sum(divmod(int(c) * (1 + i % 2), 10))
               for i, c in enumerate(reversed(digits))) % 10 == 0


def number(value):
    try:
        x = Decimal(str(value).strip())
        if x.is_finite() and abs(x) <= 10**18:
            return x
    except InvalidOperation:
        pass
    raise ValueError('시세 필드가 누락되었거나 숫자가 아닙니다.')


def settlement(day, market):
    if market == '일반채권':
        return day
    while True:
        day += timedelta(days=1)
        if day.weekday() < 5 and day.isoformat() not in CLOSED['KR']:
            return day


def observations(req, terms):
    _, coupon, maturity, tenor = req.bond_id.split('-')
    pattern = rf'국고(?:채권|채)?{coupon}-{maturity}(?:\(\d{{2}}-\d{{1,2}}\))?'
    seen, quotes, codes = set(), [], set()
    for row in req.rows:
        if row.get('mrktCtg') != req.market:
            if req.source == 'manual':
                raise ValueError('선택한 시장과 입력 행의 시장이 다릅니다.')
            continue
        day = date.fromisoformat(str(row.get('basDt', '')))
        if not req.start <= day <= req.end:
            if req.source == 'manual':
                raise ValueError('입력 거래일이 조회 기간 밖입니다.')
            continue
        if day in seen or day.weekday() >= 5 or day.isoformat() in CLOSED['KR']:
            raise ValueError('중복 거래일 또는 휴장일 자료가 있습니다.')
        seen.add(day)
        code = str(row.get('isinCd', '')).strip()
        if not valid_isin(code) or not re.fullmatch(pattern, ''.join(str(row.get('itmsNm')).split())):
            raise ValueError('종목명·ISIN 검증에 실패했습니다. 원본을 확인하세요.')
        if req.source == 'fsc' and req.market == 'KTS' and number(row.get('xpYrCnt')) != int(tenor)//100:
            raise ValueError('국고채 발행 연한이 다릅니다.')
        codes.add(code)
        if len(codes) != 1:
            raise ValueError('복수 ISIN이 검색되어 합산하지 않았습니다.')
        qty = number(row.get('trqu'))
        if qty < 0 or qty != int(qty):
            raise ValueError('거래량이 올바르지 않습니다.')
        if not qty:
            continue
        price, ytm = number(row.get('clprPrc')), number(row.get('clprBnfRt'))
        if not (price > 0 and -20 < ytm < 100) or (req.source == 'fsc' and not
                0 < number(row.get('loprPrc')) <= price <= number(row.get('hiprPrc'))):
            raise ValueError('저가·종가·고가 또는 수익률 범위를 확인하세요.')
        settle = settlement(day, req.market)
        if day < terms.issue or settle >= terms.maturity:
            raise ValueError('발행 전 또는 만기 이후 거래입니다.')
        model = evaluate(terms, settle, 'yield_pct', float(ytm), 100, 0)
        diff = {kind: float(price) - 100*model[kind] for kind in ('dirty', 'clean')}
        # Diagnostic screen, not a certification of official exchange yield conventions.
        limit = 1 + 100 * model['dv01_per100'] * 2
        if min(map(abs, diff.values())) > limit:
            raise ValueError(f'{day} 종가와 YTM 대사 실패 · 종목·가격 단위를 확인하세요.')
        if req.basis != 'price' and abs(diff[req.basis]) > limit:
            raise ValueError(f'{day} 선택한 가격 기준과 YTM이 맞지 않습니다. 종가 수익률로 조회하세요.')
        value = float(price) + (100 * model['accrued'] if req.basis == 'clean' else 0)
        quotes.append(dict(day=day, settle=settle, price=float(price), ytm=float(ytm),
                           volume=str(int(qty)), value=value, diff=diff, action='', nav=None))
    if not quotes:
        raise ValueError('조건에 맞는 거래가 없습니다. 기간 또는 시장을 변경하세요.')
    quotes.sort(key=lambda q: q['day'])
    return codes.pop(), quotes, len(seen)-len(quotes)


def run(req):
    row, terms = load_terms(req)
    if row['namespace'] != 'actual' or row['source_id'] != 'mofe_ktb_notice' or terms.profile != 'KTB_ISSUE_MODEL':
        raise ValueError('실제 국고채 발행조건만 지원합니다.')
    today = datetime.now(timezone(timedelta(hours=9))).date()
    if not terms.issue <= req.start <= req.end < min(today, terms.maturity) or (req.end-req.start).days > 730:
        raise ValueError('발행일 이후, 만기 전, 어제까지 최대 730일을 선택하세요.')
    isin, quotes, zero = observations(req, terms)
    result = dict(isin=isin, quotes=quotes, zero=zero, summary=None,
                  missing=business_gap(req.start-timedelta(days=1), req.end, 'KR')-len(quotes)-zero)
    # Orders are decided before the execution print. Never filter on same-day closing volume.
    entry = next((i for i in range(len(quotes)) if not req.min_previous_volume or
                  (i and int(quotes[i-1]['volume']) >= req.min_previous_volume)), None)
    if entry is None:
        return dict(result, status='직전 거래량 조건을 충족한 뒤 매수할 거래일이 없습니다.')
    first = quotes[entry]
    first['action'] = '매수'
    target = first['day'] + timedelta(days=req.holding_days)
    last = next((i for i in range(entry+1, len(quotes)) if quotes[i]['day'] >= target), None)
    if last is None:
        return dict(result, status=f'{target} 이후 매도 거래가 없어 미청산 상태입니다.')
    if req.basis != 'price' and len(quotes) < 3:
        raise ValueError('이표 포함 분석은 가격·YTM 관측이 3건 이상 필요합니다.')
    exit_quote = quotes[last]
    exit_quote['action'] = '매도'
    flows = cashflows(terms, first['settle'])[0] if req.basis != 'price' else []
    fee = req.cost_bp / 10000
    initial = first['value'] * (1+fee)
    peak, mdd = 100., 0.
    for q in quotes[entry:last+1]:
        income = sum(100*f['coupon'] for f in flows if f['payment'] <= q['settle'])
        q['nav'] = 100*(q['value']*(1-fee if q is exit_quote else 1)+income)/initial
        peak = max(peak, q['nav'])
        mdd = min(mdd, 100*(q['nav']/peak-1))
    costs = fee*(first['value']+exit_quote['value'])
    return dict(result, status='청산 완료', summary=dict(
        entry=first['day'], exit=exit_quote['day'], target=target, income=income, costs=costs,
        pnl=exit_quote['value']-first['value']+income-costs, net_pct=exit_quote['nav']-100, mdd=mdd))
