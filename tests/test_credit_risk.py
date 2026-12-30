import unittest
import json
from pathlib import Path
from scripts.credit_risk import ratings,monitor


def series(*rows):
    return ratings([('20260814000001',[[['평가일'],*rows]])])


class Risk(unittest.TestCase):
    def test_chronology_and_conflicts(self):
        first=['2024.1.1','회사채','AA+','한국기업평가']
        last=['2025-02-01','회사채','AA','한국기업평가']
        self.assertEqual(series(last,first,first)[0]['points'][-1]['delta'],-1)
        self.assertFalse(series(first,last,[last[0],'회사채','AAA',last[3]]))
        self.assertFalse(series(['2026.02','회사채','AA',last[3]],['2026.02.01','기업어음','A1',last[3]]))
        other=series(first,[last[0],'회사채','AA','한국신용평가'])
        self.assertTrue(all(s['points'][0]['delta'] is None for s in other))

    def test_actual_disclosures(self):
        root=Path(__file__).parents[1]/'scripts'
        feed=json.loads((root/'issue_snapshot.json').read_text('utf8'))
        data=monitor(feed)['rows']
        self.assertEqual(len(data),len({r['key'] for r in data}))
        for r in data:
            if r['prior'] is None:
                self.assertFalse(r['flags'])
            if r['name']=='롯데렌탈' and feed['day']=='2026-12-29':
                self.assertEqual(r['due'],1300+1070+1130+1500)
            if r['receipt']=='20260814002655':
                self.assertIn(dict(agency='한기평',day='2026-06-18',previous='AA+',grade='AA',delta=-1),r['changes'])
            self.assertTrue(0<=r['share']<=100)
        self.assertTrue(data)
