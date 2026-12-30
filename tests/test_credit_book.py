"""Synthetic tickets, not exchange data."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'desk'))
from engine.credit_book import run,price

term=dict(isin='KR6000000001',name='검산 가',issuer='검산',rate='고정',interest='이표채',
          coupon=4,paid='2025-01-01',maturity='2027-01-01')
day='2026-01-01'


def ticket(i=1,side='buy',units=100,y=4,**args):
    return dict({'id':str(i),'side':side,'units':units,'yield':y,'fee':0,'market':False,'term':term},**args)


class Paper(unittest.TestCase):
    def setUp(self):
        self.buy=run(dict(day=day,ticket=ticket()))['order']

    def test_par_coupon_redemption(self):
        self.assertEqual(price(term,day,4),10000)
        d=run(dict(day='2027-01-01',events=[self.buy]))
        self.assertEqual((d['income'],d['cash'],len(d['positions'])),(40000,1000040000,0))
        self.assertEqual(len(d['flows']),4)
        self.assertEqual(run(dict(day='2026-04-01',ticket=ticket()))['income'],0)

    def test_partial_fifo_reversal(self):
        second=run(dict(day=day,events=[self.buy],ticket=ticket(2,y=6)))['order']
        d=run(dict(day=day,events=[self.buy,second],ticket=ticket(3,'sell',110,y=4)))
        self.assertEqual(d['realized'],100000-round(second['gross']/10))
        self.assertEqual(d['positions'][0]['units'],90)
        x=run(dict(day=day,events=[self.buy,second,d['order'],dict(id='4',reverse='3')]))
        self.assertEqual(x['positions'][0]['units'],200)
        self.assertEqual(x['realized'],0)

    def test_limits(self):
        for t in [ticket(side='sell'),ticket(y='nan'),ticket(units=100001),ticket(units=1.2),
                  ticket(term=dict(term,rate='변동')),ticket(market=True)]:
            with self.assertRaises(ValueError):
                run(dict(day=day,ticket=t))
        with self.assertRaises(ValueError):
            run(dict(day=day,events=[self.buy,self.buy]))
        with self.assertRaises(ValueError):
            run(dict(day=day,events=[self.buy],ticket=ticket(2,market=True),
                     quotes=[dict(day=day,isin=term['isin'],ytm=4,name='검산',volume='5')]))

    def test_repricing_and_target(self):
        b=dict(day=day,events=[self.buy],steps=2,jump=50,spread=50)
        x=run(b)['totals']
        self.assertGreater(x['dv01'],0)
        self.assertEqual(x['combined'],round(100*(100/(1.01375)+100/(1.01375**2)+100/(1.01375**3)+10100/(1.01375**4)))-1000000)
        self.assertEqual(run(dict(b,target='other'))['totals']['combined'],x['spread'])
        self.assertEqual(run(dict(b,spread=0,steps=0))['totals']['combined'],0)
