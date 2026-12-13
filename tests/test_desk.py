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
