import unittest
from unittest.mock import patch
from bs4 import BeautifulSoup
from scripts import issuer_credit as ic


class CreditTest(unittest.TestCase):
    def test_cumulative_and_units(self):
        def parse(total):
            return ic.parse_tables(BeautifulSoup(f"""
                <table>재무상태표 2026.09.30 (단위:백만원)</table>
                <table><tr><td>자산총계</td><td>{total}</td></tr>
                <tr><td>부채총계</td><td>200</td></tr>
                <tr><td>자본총계</td><td>100</td></tr></table>
                <table>손익계산서 2026.09.30 (단위:백만원)</table>
                <table>3개월 누적<tr><td>매출액(주21,26,29)</td><td>70</td><td>250</td><td>8</td><td>20</td></tr>
                <tr><td>영업이익</td><td>7</td><td>(25)</td><td>2</td><td>4</td></tr>
                주당순이익(단위:원)</table>""",'html.parser'),'2026-09-30')
        result = parse(300)
        self.assertEqual(result['amounts']['sales'],2.5)
        self.assertEqual(result['margin'],-10)
        self.assertEqual(result['leverage'],200)
        self.assertIsNone(result['liquidity'])
        self.assertIsNone(parse(310))

    @patch.object(ic,'financials',return_value=None)
    def test_legal_entity_and_month_end(self, mock):
        def row(i,maturity,key='a'):
            return dict(isin=i,name=i,issuer='동명',issuer_id=key,paid='2025-01-01',maturity=maturity,amount='100000000')
        feed=dict(day='2026-11-30',rows=[row('a','2027-02-28'),row('b','2027-03-01'),
                  row('c','2027-11-30'),row('d','2027-12-01'),row('e','2027-01-31','b'),
                  row('f','2026-11-30'),row('g','2027-01-01',None)])
        result=ic.analyze(feed,'a')
        self.assertEqual(result['year'],3)
        self.assertEqual(result['buckets'],[1,1,1,1,0])
        self.assertTrue(ic.analyze(feed,'g')['missing'])
        self.assertTrue(ic.analyze(feed,'z')['missing'])
        mock.assert_called_once()
