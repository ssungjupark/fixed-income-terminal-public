"""Synthetic observations only, against a published issue's immutable coupon terms."""
from datetime import date
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'desk'))
from services import db
from dispatch import route


class Trades(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db.DATABASE = Path(tmp.name)/'test.sqlite'
        db.initialize()
        bond = route('/bonds/KTB-03250-3512-1000', None, None, None)
        self.req = dict(source='fsc', market='KTS', start='2026-06-08', end='2026-06-12',
                        min_previous_volume=0, holding_days=1, cost_bp=1, basis='dirty',
                        bond_id=bond['bond_id'], version_id=bond['version_id'])
        # June 10 is a reserve deadline. June 9 and 10 both settle on June 11.
        self.rows = [dict(basDt='202606'+day, itmsNm='국고03250-3512(25-11)', mrktCtg='KTS',
                          isinCd='KR0000000005', xpYrCnt='10', trqu=vol, clprBnfRt='3.25',
                          clprPrc=price, loprPrc=price-1, hiprPrc=price+1)
                     for day, price, vol in [('08',10161.6,20), ('09',10000.9,1), ('10',10000.9,5)]]

    def calc(self, **options):
        return route('/analytics/ktb-trades', dict(self.req, rows=self.rows) | options, None, None)

    def test_reserve_days(self):
        from services.ktb_trades import settlement
        for month in (9,12):
            day = date(2026,month,8)
            self.assertEqual(settlement(day,'KTS'),date(2026,month,10))
            self.assertEqual(settlement(day,'일반채권'),day)
        self.assertEqual(settlement(date(2025,10,1),'KTS'),date(2025,10,10))
        self.assertEqual(settlement(date(2026,6,9),'KTS'),date(2026,6,11))

    def test_coupon_and_cost(self):
        r = self.calc(rows=self.rows[::-1])
        s = r['summary']
        self.assertEqual(s['income'], 162.5)
        self.assertAlmostEqual(s['pnl'], 10000.9+162.5-10161.6-(10000.9+10161.6)*.0001)
        self.assertAlmostEqual(s['net_pct'], 100*s['pnl']/(10161.6*1.0001))
        self.assertEqual(r['missing'], 2)
        self.assertEqual(self.calc(basis='price')['summary']['income'], 0)
        with self.assertRaises(ValueError):
            self.calc(basis='clean')

    def test_prior_volume_and_open_position(self):
        s = self.calc(min_previous_volume=10)['summary']
        self.assertEqual(s['entry'], date(2026,6,9))
        self.assertEqual(s['income'], 0)
        self.assertIsNone(self.calc(holding_days=30)['summary'])
        self.assertIsNone(self.calc(min_previous_volume=21)['summary'])
        self.rows[1]['trqu'] = 0
        r = self.calc(basis='price')
        self.assertEqual(r['zero'], 1)
        self.assertEqual(r['summary']['exit'], date(2026,6,10))

    def test_separate_market_and_bad_records(self):
        other = dict(self.rows[0], mrktCtg='일반채권')
        self.assertEqual(len(self.calc(rows=self.rows+[other])['quotes']), 3)
        with self.assertRaises(ValueError):
            self.calc(source='manual', rows=self.rows+[other])
        for change in [dict(isinCd='KR0000000001'), dict(xpYrCnt=5), dict(itmsNm='국고채원금03250-3512'),
                       dict(hiprPrc=500), dict(trqu=-5), dict(trqu='NaN'), dict(clprBnfRt=15),
                       dict(basDt='20260609'), dict(isinCd='KR103503GG94')]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.calc(rows=[self.rows[0] | change]+self.rows[1:])

    def test_weekend_and_clean_accrual(self):
        rows = [dict(x, clprPrc=10000, loprPrc=9999, hiprPrc=10001) for x in self.rows]
        rows[2]['basDt'] = '20260612'
        r = self.calc(rows=rows, basis='clean', holding_days=4, cost_bp=0)
        self.assertEqual(r['quotes'][-1]['settle'], date(2026,6,15))
        self.assertAlmostEqual(r['summary']['pnl'], 162.5*(1/182+5/183))
