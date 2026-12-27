"""Synthetic marks only. Do not commit personal market observations."""
import sys
import unittest
from pathlib import Path
from datetime import date, timedelta
from statistics import stdev
from math import log

desk=Path(__file__).resolve().parents[1]/'desk'
if desk.is_dir():
    sys.path.insert(0,str(desk))

from engine import rv
from engine.bonds import Terms
from engine.curves import Curve


class RelativeValue(unittest.TestCase):
    def setUp(self):
        self.p=rv.Settings(start='2026-01-01',end='2026-02-01',window=5,fee=1,hold=10)
        self.terms=Terms(date(2025,1,15),date(2025,1,15),date(2030,1,15),.04,2,'KTB_ISSUE_MODEL','KRW')

    def test_flat_curve_independent_discount_and_dv01(self):
        curve=Curve((1.,5.),(-2*log(1.02),-10*log(1.02)))
        def present(y):
            return sum((200+(10000 if i==8 else 0))/(1+y/2)**i for i in range(1,9))
        dv,fair=rv.risk_metrics(self.terms,date(2026,1,15),curve,4,10000)
        self.assertAlmostEqual(fair,4,places=9)
        self.assertAlmostEqual(dv,(present(.0399)-present(.0401))/2,places=8)
        with self.assertRaises(ValueError):
            rv.risk_metrics(self.terms,date(2026,1,15),curve,4,9400)

    def test_prior_only_sample_z(self):
        self.assertIsNone(rv.zscore([0]*5,5,5))
        self.assertIsNone(rv.zscore([1,2],8,5))
        self.assertAlmostEqual(rv.zscore([900,1,2,3,4,5],11,5),8/stdev(range(1,6)))

    def replay(self,volume=0,remove=(),stop=13,fee=1):
        a,b=[dict(name=name,terms=self.terms,points={}) for name in 'AB']
        days=[date(2026,1,2)+timedelta(days=n) for n in range(20)]
        days=[d for d in days if d.weekday()<5][:stop]
        for i,d in enumerate(days):
            row=dict(ytm=4,price=10000,volume='20',dv01=2,settle=d,gap=0)
            a['points'][d]=dict(row,gap=[1,-1,1,-1,0,5,4,4,-2,-2,-2,0,0][i],price=10020 if i>=10 else 10000)
            if i not in remove:
                b['points'][d]=dict(row,dv01=6)
        return rv.stress(self.p.model_copy(update={'volume':volume,'fee':fee}),a,b)

    def test_execution_lag_sizes_coupons_costs(self):
        q=self.replay()
        t=q['trades'][0]
        self.assertEqual((t['signal'].day,t['entry'].day,t['exit_signal'].day,t['exit'].day),(9,13,14,16))
        self.assertEqual((t['long_face'],t['short_face'],t['net_dv01']),(75000000,25000000,0))
        self.assertEqual(t['coupon'],1000000)
        self.assertEqual(t['fees'],20015)
        self.assertEqual(t['funding'],round(437500*3/365))
        self.assertEqual(t['pnl'],150000+1000000-t['fees']-t['funding'])

    def test_volume_missing_days_and_no_forced_close(self):
        self.assertIsNone(self.replay(volume=21)['net_pct'])
        self.assertEqual(self.replay(remove=(7,))['trades'][0]['entry'].day,14)
        held=self.replay(stop=10)
        self.assertFalse(held['trades'])
        self.assertIsNotNone(held['open'])
        self.assertEqual(held['order']['reason'],'평균 회귀')
        self.assertEqual(self.replay(remove=(7,8,9,10))['expired'],1)

    def test_stress_replays_and_missing_tail(self):
        trial=self.replay(fee=1.7)
        self.assertEqual([s['fee'] for s in trial['sensitivity']],[0,1,1.7,2,5])
        self.assertEqual(trial['sensitivity'][1]['cost'],20015)
        self.assertEqual(trial['sensitivity'][2]['net_pct'],trial['net_pct'])
        self.assertGreater(trial['stale'],0)
        self.assertEqual(trial['longest_gap'],0)
        self.assertEqual(self.replay(remove=(7,8))['longest_gap'],2)
        self.assertEqual(self.replay(stop=10)['sensitivity'][1]['cost'],10000)
        self.assertFalse(self.replay(volume=21)['sensitivity'])

    def test_bad_configuration(self):
        for change in [dict(a=self.p.b),dict(exit=2),dict(end=self.p.start-timedelta(days=1))]:
            with self.assertRaises(ValueError):
                rv.validate(self.p.model_copy(update=change))
