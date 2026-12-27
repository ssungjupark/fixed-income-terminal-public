import unittest
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import patch

from api.latest import bundled, collect, tail
from scripts.policy_decisions import fomc, RSS, FED


class LatestRates(unittest.TestCase):
    def test_ecos_spans_old_snapshot_and_paginates(self):
        import json
        from datetime import date
        from api.latest import ecos, ITEMS
        items=[x for x in ITEMS if x[1]=='817Y002']
        base={'series':{i[0]:{'points':[['2026-12-08']]} for i in items}}
        rows=[dict(STAT_CODE=i[1],ITEM_CODE1=i[2],ITEM_NAME1=i[3],UNIT_NAME='연%',TIME='20261209',DATA_VALUE='3.25') for i in items]
        padding=[dict(ITEM_CODE1='other')]*1000
        def page(data):
            return json.dumps({'StatisticSearch':dict(row=data,list_total_count=1000+len(rows))})
        with patch.dict('os.environ',{'ECOS_API_KEY':'test'}),patch('api.latest.fetch',side_effect=[page(padding),page(rows)]) as f:
            result=ecos('817Y002',base,date(2026,12,27))
        self.assertEqual(result['KR_GOV10']['2026-12-09'],Decimal('3.25'))
        self.assertIn('/1001/2000/817Y002/D/20261208/20261227',f.call_args.args[0])

    def test_fomc_announced_before_daily_fixing_and_effective_date(self):
        url = FED + '/newsevents/pressreleases/monetary20261209a.htm'
        note = url[:-4]+'1.htm'
        docs = {RSS: '<rss><channel><item><title>Federal Reserve issues FOMC statement</title>'
                     f'<link>{url}</link><pubDate>Wed, 9 Dec 2026 19:00:00 GMT</pubDate></item></channel></rss>',
                note: '<p>Effective December 10, 2026, the Federal Open Market Committee directs the Desk</p>'}
        for sentence, expected in [
            ('raise the target range for the federal funds rate by 1/4 percentage point to 4 to 4-1/4 percent', (4,4.25,25)),
            ('lower the target range for the federal funds rate by ½ percentage point to 3½ to 3¾ percent', (3.5,3.75,-50)),
            ('maintain the target range for the federal funds rate at 3-3/4 to 4 percent', (3.75,4,0))]:
            docs[url] = f'<p>The Committee decided to {sentence}.</p><a href="{note}">Implementation Note</a>'
            p = fomc(docs.__getitem__, datetime(2026,12,9,19,1,tzinfo=timezone.utc))
            self.assertEqual(tuple(float(p[k]) for k in ('low','high','bp')),expected)
            self.assertEqual(p['effective'], '2026-12-10')
        with self.assertRaises(ValueError):
            fomc(docs.__getitem__, datetime(2026,12,9,18,59,tzinfo=timezone.utc))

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
        with patch('api.latest.fomc', side_effect=ValueError()), patch('api.latest.bok', side_effect=ValueError()), \
                patch('api.latest.ecos', side_effect=ValueError()), patch('api.latest.nyfed', side_effect=ValueError()), \
                patch('api.latest.treasury', return_value={'US_T120': {latest[0]: new}}):
            result = collect(base)
        self.assertEqual(list(result['series']), ['US_T120'])
        self.assertEqual(list(result['spreads']), ['US_10_2'])
        self.assertEqual(list(result['sources'].values()).count(None), 4)
        self.assertEqual(result['policies'], {'US':None,'KR':None})
        self.assertEqual(Decimal(result['series']['US_T120'][-1][1]), new)
        self.assertEqual(result['base'], base['version'])
        self.assertNotEqual(result['version'], result['base'])
