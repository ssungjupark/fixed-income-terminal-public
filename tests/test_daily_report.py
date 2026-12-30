"""G6 controls with synthetic figures. No protected observations in fixtures."""
import unittest
import base64
import io
import json
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
desk=Path(__file__).resolve().parents[1]/'desk'
if desk.exists():sys.path.insert(0,str(desk))
from engine import daily_report as g
from engine.credit_book import run

DAY='2026-01-01'


class Daily(unittest.TestCase):
    def setUp(self):
        self.t=dict(cash=5000000,assets=10000000,capital=10000000,repo_debt=5000000,repo_accrued=-500,
                    repo_loan=0,repo_margin=0,receivable=0,payable=0,pnl=-500,fees=0,interest=-500,realized=0,
                    unrealized=0,nav=9999500,dv01=None)
        self.f=dict(id='c1',day=DAY,status='complete',base_ccy='KRW',revision=3,nav=9999500,positions=[],totals={'KRW':self.t})
        self.report=dict(namespace='actual',name='=SUM(1,2)',facts=self.f,portfolio_id='book')
        self.book=dict(revision=3,cash_schedule=[dict(day='2026-01-07',currency='KRW',amount=-5003500)])
        t=dict(isin='KR6000000001',name='검산',issuer='검산',rate='고정',interest='이표채',coupon=4,paid='2025-01-01',maturity='2027-01-01')
        trade=run(dict(day=DAY,ticket=dict(term=t,market=False,side='buy',units=100,fee=1,id='a',**{'yield':4})))['order']
        self.body=dict(day=DAY,events=[trade],close='c1')

    def reports(self,k):
        return self.report

    def detail(self,*args):
        return self.book

    def test_nav_and_cost_counted_once(self):
        d=g.daily(self,self.body)
        self.assertEqual(d['summary'][0][1],1009999400)
        self.assertEqual(d['summary'][2][1],-600)
        self.assertEqual(d['flows'][0][3],-3500)
        self.assertIsNone(d['summary'][8][1])
        self.assertEqual(d['id'],g.daily(self,self.body)['id'])
        self.assertIn("'=SUM",base64.b64decode(d['downloads']['csv']).decode())
        z=zipfile.ZipFile(io.BytesIO(base64.b64decode(d['downloads']['xlsx'])))
        xml=ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
        self.assertFalse(xml.findall('.//{*}f'))
        self.assertIn('1009999400',[x.text for x in xml.findall('.//{*}v')])

    def test_reject_incomplete(self):
        for key,val in [('status','partial'),('base_ccy','USD'),('revision',4),('day','2025-12-31'),('nav',0)]:
            with self.assertRaises(ValueError):
                g.combine(dict(self.report,facts=dict(self.f,**{key:val})),self.book,self.body)
        with self.assertRaises(ValueError):
            g.combine(dict(self.report,namespace='synthetic'),self.book,self.body)

    def test_no_phantom_capital(self):
        self.body['events'].append(dict(id='r',reverse='a'))
        self.assertEqual(g.daily(self,self.body)['summary'][0][1],9999500)
        self.assertEqual(g.daily(self,dict(self.body,events=[]))['summary'][0][1],9999500)
