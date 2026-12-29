import json,unittest
from datetime import date
from pathlib import Path
from scripts.issue_feed import collect,term

class Issues(unittest.TestCase):
    def test_published_fields(self):
        catalog=json.loads((Path(__file__).resolve().parents[1]/'scripts/issue_snapshot.json').read_bytes())
        issues=catalog['rows']
        self.assertGreater(len(issues),1000)
        self.assertEqual(len({t['isin'] for t in issues}),len(issues))
        for t in issues:
            self.assertEqual(set(t),set('isin name issuer issuer_id paid maturity amount coupon rate interest'.split()))
            self.assertTrue(t['paid']<=catalog['day']<t['maturity'])
            self.assertTrue(int(t['amount'])>0)
        self.assertIn('공공누리',catalog['notice'])

    def test_issue_fields(self):
        r=dict(isinCd='KR6000153E38',bondIssuDt='20240312',bondExprDt='20270312',bondIssuAmt='14000000000',
               bondSrfcInrt='4.801',isinCdNm='두산310-2',bondIsurNm='두산',irtChngDcdNm='고정',bondIntTcdNm='이표채')
        day=date(2026,12,29)
        self.assertEqual(term(r,day)['coupon'],4.801)
        for diff in [dict(isinCd='KR6000153E39'),dict(bondSrfcInrt='NaN'),dict(bondExprDt='20261228')]:
            with self.assertRaises(ValueError):term(r|diff,day)

    def test_partial_and_inconsistent_pages(self):
        with self.assertRaises(ValueError):
            collect(date(2026,12,29),lambda d,n:(53,[]))
        with self.assertRaises(ValueError):
            collect(date(2026,12,29),lambda d,n:(20000+n,[]))
