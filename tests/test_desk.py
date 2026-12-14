"""Browser service contracts against the local reference vectors T01, T06 and T07."""
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'desk'))
from dispatch import route
from services import db

class DeskTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        db.DATABASE=Path(self.temp.name)/'books.sqlite'
        db.initialize()

    def call(self,path,body=None,key=None):
        return route(path,body,key,None)

    def test_terms_and_price(self):
        terms=self.call('/bonds?namespace=synthetic')
        self.assertEqual(terms['total'],5)
        actual=self.call('/bonds?currency=USD&as_of=2026-12-12&cutoff=2026-12-12T00:00:00Z')
        self.assertGreater(actual['total'],10)
        t=self.call('/bonds/SYN-T01')
        inputs=dict(bond_id=t['bond_id'],version_id=t['version_id'],settlement='2024-01-15',value=6,input_kind='yield_pct')
        priced=self.call('/analytics/price',inputs)
        self.assertAlmostEqual(priced['clean'],96.2829015972,8)
        solved=self.call('/analytics/price',dict(inputs,value=priced['clean'],input_kind='clean'))
        self.assertAlmostEqual(solved['ytm_pct'],6,7)

    def test_korean_catalog_upgrade_preserves_books(self):
        db.DATABASE=Path(self.temp.name)/'previous.sqlite'
        db.create_workspace()
        before=self.call('/portfolios',dict(name='기존 장부',namespace='synthetic'))
        self.call('/portfolios/'+str(before['id'])+'/cashflows',
                  dict(day='2024-01-15',currency='KRW',amount=10000),'prior-deposit')
        self.assertTrue(db.initialize())
        self.assertFalse(db.initialize())
        result=self.call('/bonds?currency=KRW&q=국고채&as_of=2026-12-13&cutoff=2026-12-31T00:00:00Z&limit=100')
        self.assertGreaterEqual(result['total'],15)
        self.assertEqual(len({r['bond_id'] for r in result['rows']}),result['total'])
        self.assertTrue(all(r['namespace']=='actual' for r in result['rows']))
        old=self.call('/portfolios/'+str(before['id'])+'?day=2024-01-15')
        self.assertEqual(old['revision'],1)
        self.assertEqual(self.call('/bonds/SYN-T01')['version_id'],1)

    def test_real_korean_bond_search_price_and_inverse(self):
        r=self.call('/bonds?q=국고%2003625-2912&currency=KRW&as_of=2026-12-13&cutoff=2026-12-31T00:00:00Z')
        self.assertEqual(r['total'],1)
        bond=r['rows'][0]
        self.assertEqual((bond['bond_id'],bond['coupon_pct'],bond['maturity']),
                         ('KTB-03625-2912-0300',Decimal('3.625'),date(2029,12,10)))
        self.assertEqual(self.call('/bonds?q=03625-2912&cutoff=2026-11-01T00:00:00Z')['total'],0)
        inputs=dict(bond_id=bond['bond_id'],version_id=bond['version_id'],settlement='2026-12-11',
                    value=3.5,input_kind='yield_pct')
        result=self.call('/analytics/price',inputs)
        # Six remaining payments. Simple discount over 181/182 of the first coupon period.
        d=Decimal
        coupon=d('3.625')/2
        semi=d('0.035')/2
        dirty=(sum(coupon/(1+semi)**i for i in range(6))+100/(1+semi)**5)/(1+semi*181/182)
        self.assertAlmostEqual(result['dirty'],float(dirty),10)
        self.assertAlmostEqual(result['clean'],float(dirty-coupon/182),10)
        inverse=self.call('/analytics/price',dict(inputs,input_kind='clean',value=result['clean']))
        self.assertAlmostEqual(inverse['ytm_pct'],3.5,8)
        self.assertGreater(result['dv01_position'],0)

    def test_ktb_holding_coupon_maturity_and_input_directions(self):
        row=self.call('/bonds/KTB-03625-2912-0300')
        data=dict(bond_id=row['bond_id'],version_id=row['version_id'],settlement='2026-12-10',
                  input_kind='yield_pct',value=3.625,face=1000000,shock_bp=0)
        run=lambda **kwargs:self.call('/analytics/holding',dict(data,**kwargs))
        one=run(months=6)
        self.assertAlmostEqual(one['base'],100,10)
        self.assertAlmostEqual(one['fixed_end'],100,10)
        self.assertAlmostEqual(one['pnl'],1.8125,10)
        self.assertAlmostEqual(one['position_pnl'],18125,7)
        self.assertEqual(len(one['receipts']),1)
        for kind in ('clean','dirty'):
            priced=run(input_kind=kind,value=100,months=6,shock_bp=100)
            expected=sum(1.8125/(1+.04625/2)**i for i in range(1,6))+100/(1+.04625/2)**5
            self.assertAlmostEqual(priced['shocked_end'],expected,9)
            self.assertAlmostEqual(priced['pnl'],expected+1.8125-100,9)
        end=run(months=60,shock_bp=100,funding_pct=3.65,cost=.1)
        self.assertEqual(end['horizon'],row['maturity'])
        self.assertEqual(end['shock'],0)
        self.assertAlmostEqual(end['cash'],110.875,9)
        self.assertAlmostEqual(end['pnl'],10.875-1096*.01-.1,9)
        with self.assertRaisesRegex(ValueError,'보유 종료일'):
            run(horizon='2030-01-01')

    def test_holding_cashflow_timing_and_reinvestment(self):
        result=self.call('/analytics/holding',dict(bond_id='SYN-T01',version_id=1,
            settlement='2024-07-15',input_kind='yield_pct',value=4,months=12,
            reinvest_pct=3.65,funding_pct=3.65,shock_bp=0))
        self.assertEqual(len(result['receipts']),2)
        self.assertAlmostEqual(result['cash'],4+2*.0365*181/365,10)
        self.assertAlmostEqual(result['funding'],3.65,10)
        self.assertAlmostEqual(result['pnl'],.35+2*.0365*181/365,9)

    def test_search_uses_visible_version_before_applying_filters(self):
        original=self.call('/bonds/SYN-T01')
        new=dict(original,version_id=10000,coupon_pct=Decimal('5'),available_at='2025-01-01T00:00:00+00:00')
        with db.connect() as conn:
            columns=','.join(new)
            conn.execute(f"INSERT INTO bond_terms({columns}) VALUES({','.join('?' for _ in new)})",tuple(new.values()))
        url='/bonds?namespace=synthetic&q=SYN-T01&as_of=2025-02-01&cutoff='
        self.assertEqual(self.call(url+'2024-12-31T23:59:59Z')['rows'][0]['version_id'],original['version_id'])
        result=self.call(url+'2025-01-01T00:00:00Z')
        self.assertEqual((result['total'],result['rows'][0]['version_id']),(1,10000))
        self.assertEqual(self.call(url+'2025-01-01T00:00:00Z&max_coupon=4')['total'],0)
        self.assertEqual(self.call('/bonds/SYN-T01?version_id=1')['coupon_pct'],Decimal('4'))

    def test_report_reads_exact_close_including_partial_valuation(self):
        url='/portfolios/'+str(self.call('/portfolios',dict(name='보고서 검산',namespace='synthetic'))['id'])
        day='2024-01-15'
        self.assertEqual(self.call('/reports'),[])
        self.call(url+'/cashflows',dict(day=day,currency='KRW',amount=10000),'deposit')
        self.call(url+'/trades',dict(day=day,settle=day,bond_id='SYN-T01',version_id=1,face=100,
                  side='buy',basis='clean',price=99,ai=0,reference='검산'),'trade')
        partial=self.call(url+'/valuations',dict(day=day))
        full=self.call(url+'/valuations',dict(day=day,marks=[dict(version_id=1,day=day,basis='clean',price=101,ai=0,reference='검산')]))
        self.assertNotEqual(full['id'],partial['id'])
        self.assertEqual([r['id'] for r in self.call('/reports')],[full['id'],partial['id']])
        for close in (full,partial):
            doc=self.call('/reports/'+close['id'])
            self.assertEqual(doc['namespace'],'synthetic')
            self.assertEqual(doc['facts'],close)
        self.assertIsNone(partial['nav'])
        self.assertEqual(partial['coverage'],{'held':1,'priced':0})
        self.assertEqual(Decimal(full['nav']),Decimal(10002))
        with self.assertRaisesRegex(LookupError,'이 브라우저'):
            self.call('/reports/missing')

    def test_curves_and_strategy(self):
        data=json.loads((ROOT/'site/data/terminal.json').read_text(encoding='utf8'))
        markets={'KR':{},'US':{}}
        for ident,s in data['series'].items():
            if not (ident.startswith('KR_GOV') or s['source']=='treasury' and s['kind']=='par_yield'):continue
            for d,rate,*_ in s['points']:
                if '2026-10-01'<=d<='2026-12-07':markets[s['market']].setdefault(d,[]).append([s['months']/12,float(rate)/100])
        snap=db.snapshot(dict(mode='latest_revised',as_of='2026-12-07',knowledge_cutoff=data['updated']),dict(markets=markets,version=data['version'],updated=data['updated']))
        for market in ('KR','US'):
            c=self.call('/curves/fit',dict(market=market,snapshot_id=snap['id']))
            self.assertEqual(c['approved'],market=='US')
            self.assertTrue(c['overlays'][0]['changes'])
        b=self.call('/backtests',dict(curve_id=c['id'],start='2026-10-01',end='2026-12-07'))
        self.assertEqual(len(b['results']),3)
        c=self.call('/curves/fit',{'market':'T06'})
        s=self.call('/scenarios',dict(curve_id=c['id'],nodes=[dict(years=1,bp=0)]))
        saved=self.call('/scenarios/'+s['id'])
        self.assertEqual(saved,dict(curve_id=c['id'],nodes=[dict(years=1,bp=0)],spread_shock_bp=0))
        r=self.call('/strategies/compare',dict(curve_id=c['id'],scenario_id=s['id']))
        self.assertAlmostEqual(r['carry']['pnl'],4.63175734,7)

    def ktb_snapshot(self):
        data=json.loads((ROOT/'site/data/terminal.json').read_text(encoding='utf8'))
        history={}
        for key,series in data['series'].items():
            if not key.startswith('KR_GOV'):
                continue
            self.assertEqual((series['source'],series['kind']),('ecos','benchmark_ytm'))
            for day,rate,*_ in series['points']:
                if day <= '2026-12-08':
                    history.setdefault(day,[]).append([series['months']/12,float(rate)/100])
        feed=dict(markets={'KR':history},version=data['version'],updated=data['updated'])
        snap=db.snapshot(dict(mode='latest_revised',as_of='2026-12-08',
                              knowledge_cutoff='2026-12-14T00:00:00Z'),feed)
        return snap,history

    def test_ktb_discount_repricing_roll_and_missing_tenor(self):
        from services.curves import construct
        snap,history=self.ktb_snapshot()
        model=self.call('/curves/fit',dict(market='KTB',snapshot_id=snap['id'],model='points'))
        self.assertTrue(model['approved'])
        self.assertEqual(model['currency'],'KRW')
        self.assertEqual(len(model['nodes']),8)
        self.assertFalse(construct('KTB',history['2026-12-08'][:-1])[0])
        self.assertFalse(construct('KR',history['2026-12-08'])[0])
        # Independent annuity formula and geometric DF interpolation on the coupon grid.
        for day,quotes in history.items():
            curve,errors,_=construct('KTB',quotes)
            self.assertIsNotNone(curve,day)
            left,prev,total=0,1.,0.
            for (t,y),node in zip(sorted(quotes),curve.nodes()):
                right=int(2*t)
                df=node['df']
                total+=sum(prev*(df/prev)**((k-left)/(right-left)) for k in range(left+1,right+1))
                factor=(1+y/2)**(-right)
                target=100*factor+1.5*(1-factor)/(y/2)
                self.assertAlmostEqual(100*df+1.5*total,target,8,day)
                left,prev=right,df
        roll=self.call('/strategies/compare',dict(curve_id=model['id'],tenor=2,months=12))['carry']
        df1,df2=[v['df'] for v in model['nodes'][:2]]
        self.assertAlmostEqual(roll['roll'],100*(df1-df2**.5),9)
        self.assertAlmostEqual(roll['pnl'],100*(df1-df2),9)
        bond=self.call('/bonds/KTB-03250-3512-1000')
        request=dict(curve_id=model['id'],bond_id=bond['bond_id'],version_id=bond['version_id'],
                     settlement='2026-12-08',months=12)
        result=self.call('/strategies/compare',request)
        carry=result['carry']
        self.assertAlmostEqual(carry['receipts'],3.25,9)
        self.assertAlmostEqual(carry['carry']+carry['roll'],carry['pnl'],9)
        self.assertGreater(result['risk']['parallel_dv01'],0)
        with self.assertRaisesRegex(ValueError,'관측일 불일치'):
            self.call('/strategies/compare',dict(request,settlement='2026-12-09'))

    def test_korean_calendar_and_strategy_cashflows(self):
        from engine.market import business_gap
        snap,history=self.ktb_snapshot()
        model=self.call('/curves/fit',dict(market='KTB',snapshot_id=snap['id'],model='points'))
        self.assertEqual(business_gap(date(2026,10,2),date(2026,10,6),'KR'),1)
        self.assertEqual(business_gap(date(2026,10,2),date(2026,10,6),'US'),2)
        run=self.call('/backtests',dict(curve_id=model['id'],start='2026-09-30',end='2026-10-02',fee_bp=1))
        self.assertEqual(run['market'],'KR')
        self.assertEqual(run['excluded'],[])
        buy,mark=[self.call('/curves/fit',dict(market='KTB',snapshot_id=snap['id'],day=day,model='points'))
                  for day in ('2026-10-01','2026-10-02')]
        def discount(curve,t):
            left,prev=0,1.
            for node in curve['nodes']:
                right=node['years']
                if t<=right:
                    return prev*(node['df']/prev)**((t-left)/(right-left))
                prev,left=node['df'],right
        # ACT/ACT across full calendar years. Both dates fall in 365-day years.
        for result,tenors in zip(run['results'],[[5],[2,8],[2,3.5,5,6.5,8]]):
            self.assertEqual(result['trades'][0]['execution'],date(2026,10,1))
            expected=0
            for tenor in tenors:
                maturity=date(2026+int(tenor),10,1) if int(tenor)==tenor else date(2027+int(tenor),4,1)
                year=maturity.year
                fraction=(maturity-date(year,1,1)).days/(date(year+1,1,1)-date(year,1,1)).days
                t=year-2027+92/365+fraction
                expected+=100/len(tenors)*discount(mark,t-1/365)/discount(buy,t)
            self.assertAlmostEqual(result['rows'][-1]['nav'],expected/1.0001,8)
            self.assertAlmostEqual(result['gross_return_pct'],expected-100,8)

    def test_report_t14_excludes_deposits_and_checks_currency(self):
        url='/portfolios/'+str(self.call('/portfolios',dict(name='T14',namespace='synthetic'))['id'])
        self.call(url+'/cashflows',dict(day='2024-02-01',currency='KRW',amount=100),'deposit')
        self.call(url+'/trades',dict(day='2024-02-02',settle='2024-02-02',bond_id='SYN-T01',
                  version_id=1,face=100,side='buy',basis='clean',price=100,ai=0,reference='검산'),'buy')
        def close(day, price, level, currency='KRW'):
            mark=dict(version_id=1,day=day,basis='clean',price=price,ai=0,reference='검산')
            benchmark=dict(name='총수익',currency=currency,day=day,level=level)
            saved=self.call(url+'/valuations',dict(day=day,marks=[mark],benchmark=benchmark))
            return self.call('/reports/'+saved['id'])['facts']
        close('2024-02-02',100,100)
        self.call(url+'/cashflows',dict(day='2024-02-05',currency='KRW',amount=100),'topup')
        first=close('2024-02-05',110,110)
        second=close('2024-02-06',131,120)
        self.assertEqual(Decimal(first['period_pnl'])+Decimal(second['period_pnl']),31)
        self.assertEqual(Decimal(second['twr_pct']),21)
        self.assertAlmostEqual(float(second['cumulative_excess_pp']),1,10)
        self.assertIsNone(close('2024-02-06',131,120,'USD')['excess_pp'])

    def test_repo_substitution_margin_and_report(self):
        url='/portfolios/'+str(self.call('/portfolios',dict(name='RP',namespace='synthetic'))['id'])
        self.call(url+'/cashflows',dict(day='2024-07-01',currency='KRW',amount=2000000),'deposit')
        trade=dict(day='2024-07-02',settle='2024-07-02',bond_id='SYN-T01',version_id=1,
                   face=500000,side='buy',basis='clean',price=100,ai=0,reference='검산')
        for key in ['a','b']:
            self.call(url+'/trades',trade,key)
        pledge=dict(version_id=1,lot=2,face=500000,dirty=100,haircut_pct=3)
        ticket=dict(day='2024-07-10',end='2024-07-17',principal=400000,rate_pct='3.65',currency='KRW',
                    basis='ACT/365F',direction='borrow',counterparty='합성',reference='검산',collateral=[pledge])
        self.call(url+'/repos',ticket,'borrow')
        def report(day):
            mark=dict(version_id=1,day=day,basis='dirty',price=100,ai=0,reference='검산')
            saved=self.call(url+'/valuations',dict(day=day,marks=[mark]))
            return self.call('/reports/'+saved['id'])['facts']
        initial=report('2024-07-11')
        self.assertEqual(Decimal(initial['nav']),1999960)
        self.assertEqual(Decimal(initial['totals']['KRW']['repo_debt']),400000)
        self.call(url+'/repos/allocations',dict(day='2024-07-12',repo_seq=4,reference='대체',
                  collateral=[dict(pledge,lot=3)]),'replace')
        for action in ['notice','settle']:
            self.call(url+'/repos/margins',dict(day='2024-07-12',repo_seq=4,action=action,
                      amount=10000,reference='검산'),action)
        desk=self.call(url+'/repos?day=2024-07-12')
        self.assertEqual([lot['available'] for lot in desk['lots']],[500000,0])
        self.assertEqual(desk['balances']['KRW']['repo_margin'],10000)
        final=report('2024-07-17')
        self.assertEqual(Decimal(final['nav']),2019720)
        self.assertEqual(Decimal(final['totals']['KRW']['repo_debt']),0)
        self.assertEqual(Decimal(final['totals']['KRW']['reconciliation']),0)

    def test_book_and_repo(self):
        book=self.call('/portfolios',dict(name='T01',namespace='synthetic'))
        url='/portfolios/'+str(book['id'])
        day='2024-01-15'
        cash=dict(day=day,currency='KRW',amount=100000)
        self.call(url+'/cashflows',cash,'deposit')
        self.call(url+'/cashflows',cash,'deposit')
        trade=dict(day=day,settle=day,bond_id='SYN-T01',version_id=1,face='100',side='buy',basis='clean',price='99',ai=0,reference='T01')
        self.call(url+'/trades/preview',trade)
        self.call(url+'/trades',trade,'trade')
        desk=self.call(url+'/repos?day='+day)
        self.assertEqual(len(desk['lots']),1)
        self.assertEqual(self.call(url+'?day='+day)['revision'],2)
        close=self.call(url+'/valuations',dict(day=day,marks=[dict(version_id=1,day=day,basis='clean',price=99,ai=0,reference='T01')]))
        self.assertEqual(float(self.call('/valuations/'+close['id'])['nav']),100000)
        example=self.call('/repo/example',{})
        self.assertEqual(float(example['interest']),70000)
        self.assertEqual(len(example['cases']),3)

if __name__=='__main__':unittest.main()
