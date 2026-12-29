"""Synthetic yield observations only."""
from pathlib import Path
import sys,unittest
desk=Path(__file__).resolve().parents[1]/'desk'
if desk.exists():sys.path.insert(0,str(desk))
from engine.credit_spread import analyze, TENORS, interpolate

class Spreads(unittest.TestCase):
    def setUp(self):
        self.day='2024-01-01'
        self.terms=[dict(isin=str(i),name='일반'+str(i),issuer='회사',rate='고정',interest='이표채',
                         paid='2023-01-01',maturity=str(2024+i)+'-01-01') for i in (4,8,12)]
        self.quotes=[dict(isin=t['isin'],day=self.day,volume='1',ytm=y,name=t['name'])
                     for t,y in zip(self.terms,['4','5','5'])]
        self.nodes=[(t,.03) for t in TENORS]
    def rows(self):
        return analyze(self.day,self.quotes,self.terms,self.nodes)['rows']
    def test_out_of_sample(self):
        a,b,c=self.rows()
        self.assertEqual(b['spread'],200)
        self.assertEqual(b['fair'],150)
        self.assertEqual(b['relative'],50)
        self.assertIsNone(a['relative'])
        self.assertIsNone(c['relative'])
        self.quotes[1]['ytm']='4'
        self.assertEqual(self.rows()[1]['relative'],-50)
    def test_no_substitution(self):
        self.terms[0]['issuer']='타사'
        self.assertIsNone(self.rows()[1]['relative'])
        self.terms[0]['name']='사모'
        self.assertIsNone(self.rows()[0]['spread'])
        self.quotes[0]['day']='2024-01-02'
        with self.assertRaises(ValueError):self.rows()
    def test_grid(self):
        self.assertEqual(interpolate({1:3,3:4},2),(3.5,1,3))
        self.assertIsNone(interpolate({1:3,3:4},.7)[0])
        self.nodes.pop()
        with self.assertRaises(ValueError):self.rows()
    def test_same_tenor_and_missing(self):
        for t in self.terms:t['maturity']='2028-01-01'
        self.assertEqual(self.rows()[1]['relative'],50)
        self.quotes[0]['ytm']=None
        self.assertIsNone(self.rows()[1]['relative'])
        self.assertIsNone(self.rows()[0]['spread'])
