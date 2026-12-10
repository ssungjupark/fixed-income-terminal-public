import unittest
from decimal import Decimal
from unittest.mock import patch

from api.latest import bundled, collect, tail


class LatestRates(unittest.TestCase):
    def test_revised_baseline_and_new_equal_observation(self):
        captured = '2024-06-10T09:00:00Z'
        checked = '2024-06-11T10:00:00Z'
        series = dict(market='US',kind='par_yield',points=[
            [d, v, d, captured, [], str(Decimal(v)/100)] for d, v in
            [('2024-06-03', '4.0'), ('2024-06-07', '4.2'), ('2024-06-10', '4.3')]])
        self.assertEqual(tail(series, {'2024-06-07': Decimal('4.20')}, checked), [])
        friday, monday, tuesday = tail(series, {'2024-06-07': Decimal('4.25'),
                                                 '2024-06-11': Decimal('4.3')}, checked)
        self.assertEqual(friday[3], checked)
        self.assertEqual(monday[3], captured)
        self.assertEqual(monday[4][0][0], '2024-06-07')
        self.assertEqual(Decimal(monday[4][0][1]), 5)
        self.assertEqual(Decimal(monday[4][1][1]), 30)
        self.assertEqual(tuesday[0], '2024-06-11')
        self.assertEqual(Decimal(tuesday[4][0][1]), 0)

    def test_partial_failure_keeps_saved_observations(self):
        base = bundled()
        latest = base['series']['US_T120']['points'][-1]
        new = Decimal(latest[1]) + Decimal('0.01')
        with patch('api.latest.ecos', side_effect=ValueError()), patch('api.latest.nyfed', side_effect=ValueError()), \
                patch('api.latest.treasury', return_value={'US_T120': {latest[0]: new}}):
            result = collect(base)
        self.assertEqual(list(result['series']), ['US_T120'])
        self.assertEqual(list(result['spreads']), ['US_10_2'])
        self.assertEqual(list(result['sources'].values()).count(None), 4)
        self.assertEqual(Decimal(result['series']['US_T120'][-1][1]), new)
        self.assertEqual(result['base'], base['version'])
        self.assertNotEqual(result['version'], result['base'])
