"""Browser service contracts against the local reference vectors T01, T06 and T07."""
import json
from datetime import date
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
