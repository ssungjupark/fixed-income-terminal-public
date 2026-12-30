"""Route the terminal's local screen contracts to the browser's Python engine."""
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
import json
from urllib.parse import urlsplit, parse_qsl, unquote
from uuid import UUID
from services import bonds, db
from services import portfolio_models as pm, repo_models as rm

def route(path, body, key, feed):
    url = urlsplit(path)
    parts = [unquote(v) for v in url.path.strip('/').split('/')]
    q = dict(parse_qsl(url.query))
    day = date.fromisoformat(q['day']) if q.get('day') else datetime.now(timezone(timedelta(hours=9))).date()
    if parts == ['snapshots']:
        return db.snapshot(body, feed)
    if parts == ['bonds']:
        return bonds.search(q.get('namespace','actual'),q.get('q',''),q.get('currency'),
            date.fromisoformat(q.get('as_of',str(day))),datetime.fromisoformat(q['cutoff']) if q.get('cutoff') else datetime.now(timezone.utc),
            int(q.get('offset',0)),int(q.get('limit',15)),q.get('asset_type'),
            Decimal(q['min_coupon']) if q.get('min_coupon') else None,Decimal(q['max_coupon']) if q.get('max_coupon') else None,
            date.fromisoformat(q['maturity_from']) if q.get('maturity_from') else None,date.fromisoformat(q['maturity_to']) if q.get('maturity_to') else None)
    if parts[0]=='bonds' and len(parts)==2:
        return bonds.detail(parts[1],int(q['version_id']) if q.get('version_id') else None)
    if parts == ['analytics','holding']:
        return bonds.holding(bonds.HoldingInput(**body))
    if parts == ['analytics','ktb-trades']:
        from services import ktb_trades
        return ktb_trades.run(ktb_trades.TradeRequest(**body))
    if parts == ['analytics','price']:
        return bonds.analyze(bonds.PriceInput(**body))
    if parts==['credit','book']:
        from engine.credit_book import run
        return run(body)
    if parts==['credit','spreads']:
        from engine.credit_spread import analyze
        stamp=body['day']
        return analyze(stamp,body['quotes'],body['terms'],feed['markets']['KR'].get(stamp,[]))
    if parts==['rv-books']:
        from services.rv_book import read_all
        return read_all()
    if parts==['strategies','rv']:
        from engine import rv
        from engine.bonds import Terms
        p=rv.Settings(**body['settings'])
        groups=[]
        for tape in body['tapes']:
            b=bonds.detail(tape['id'])
            if b['source_id']!='mofe_ktb_notice' or b['namespace']!='actual':
                raise ValueError('Unsupported KTB terms')
            terms=Terms(b['issue'],b['accrual'],b['maturity'],float(b['coupon_pct']/100),b['frequency'],b['profile'],b['currency'])
            groups.append(dict(id=tape['id'],terms=terms,name=b['name'],checked=tape['checked'],rows=tape['rows']))
        return rv.run(p,groups,feed['markets']['KR'])
    if parts[0] in {"curves","scenarios","strategies","backtests"}:
        from services import curves
    if parts==['curves','fit']:return curves.build(curves.Selection(**body))
    if parts[0]=='curves':return curves.build(curves.Selection(**curves.read('curve',parts[1])))
    if len(parts)==2 and parts[0]=='scenarios':return curves.read('scenario',parts[1])
    if parts==['scenarios']:return curves.scenario(curves.Scenario(**body))
    if parts==['strategies','compare']:return curves.compare(curves.Compare(**body))
    if parts==['backtests']:return curves.run_backtest(curves.Backtest(**body))
    from services import portfolios as books, repo_api
    if parts==['repo','example']:return repo_api.example(rm.Example(**body))
    if parts==['reports','daily']:
        from engine.daily_report import daily
        return daily(books,body)
    if parts==['reports']:return books.reports()
    if len(parts)==2 and parts[0]=='reports':return books.reports(parts[1])
    if parts[0]=='valuations':return books.read_close(parts[1])
    if parts==['portfolios']:return books.list_books() if body is None else books.create(pm.Book(**body))
    if parts[0]=='portfolios':
        ident=UUID(parts[1])
        action='/'.join(parts[2:])
        if not action:return books.detail(ident,day)
        if action=='repos' and body is None:return repo_api.desk(ident,day)
        if action=='repos/stress':return repo_api.stress_book(ident,rm.Stress(**body))
        if action=='valuations':return books.close(ident,pm.Closing(**body))
        if len(parts)==5 and parts[2]=='trades':
            model,kind={'reversals':(pm.Reversal,'reverse'),'corrections':(pm.Correction,'amend')}[parts[4]]
            return books.submit(ident,key,kind,model(**body),int(parts[3]))
        model,kind={'cashflows':(pm.Cash,'cash'),'trades':(pm.Trade,'trade'),'trades/preview':(pm.Trade,'trade'),
            'reservations':(pm.Reserve,'reserve'),'repos':(rm.Contract,'repo'),'repos/preview':(rm.Contract,'repo'),
            'repos/allocations':(rm.Replace,'repo_replace'),'repos/margins':(rm.MarginEvent,'repo_margin')}[action]
        return books.submit(ident,key,kind,model(**body),preview=action.endswith('/preview'))
    raise ValueError('지원하지 않는 작업 화면입니다')

def dispatch(raw, feed_raw, report_catalog=False):
    request=json.loads(raw)
    catalog_changed=db.initialize()
    result=route(request['path'],request.get('body'),request.get('key'),json.loads(feed_raw) if feed_raw else None)
    if report_catalog:
        result={'value':result,'catalogChanged':catalog_changed}
    return json.dumps(result,default=str,allow_nan=False)
