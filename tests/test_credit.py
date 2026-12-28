import unittest,json
from pathlib import Path
from scripts.credit_data import tape, valid_isin

class Credit(unittest.TestCase):
    def setUp(self):
        self.row=dict(isinCd='KR6000153E38',itmsNm='검산1',mrktCtg='일반채권',basDt='20260120',
                      clprPrc='9999',loprPrc='9998',hiprPrc='10001',trqu='10000',trPrc='9999',clprBnfRt='4.2')

    def fetch(self,*rows):
        return lambda p:dict(header=dict(resultCode='00'),body=dict(pageNo=1,totalCount=len(rows),items=dict(item=list(rows))))

    def test_calendar_and_id(self):
        self.assertTrue(valid_isin(self.row['isinCd']))
        self.assertFalse(valid_isin('KR6000153E39'))
        q=dict(action='credit',day='2026-01-20')
        self.assertEqual(tape(q,self.fetch(self.row))['rows'][0]['ytm'],'4.2')
        self.assertEqual(tape(q,self.fetch())['rows'],[])
        self.assertEqual(tape(q,self.fetch(dict(self.row,trqu='0')))['excluded'],1)
        self.assertEqual(tape(q,self.fetch(dict(self.row,clprPrc='1')))['excluded'],1)
        self.assertIsNone(tape(q,self.fetch(dict(self.row,clprBnfRt='0')))['rows'][0]['ytm'])
        for bad in [dict(url='test'),dict(isin='xxx'),dict(name='../')]:
            with self.assertRaises(ValueError):tape(q|bad,self.fetch())
        with self.assertRaises(ValueError):tape(q,self.fetch(self.row,self.row))
        with self.assertRaises(ValueError):tape(q,self.fetch(dict(self.row,basDt='20260119')))

    def test_terms(self):
        data=json.loads((Path(__file__).resolve().parents[1]/'terminal/app/credit/terms.json').read_text(encoding='utf8'))
        self.assertEqual(len(data),len({t['name'] for t in data}))
        for t in data:
            self.assertTrue(t['url'].startswith('https://kind.krx.co.kr/external/'))
            self.assertTrue(t['paid']<t['maturity'] and 0<t['coupon']<20 and t['amount']>0)
        self.assertEqual(next(t['coupon'] for t in data if t['name']=='한진122-1'),4.077)
