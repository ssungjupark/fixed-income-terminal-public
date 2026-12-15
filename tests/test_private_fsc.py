"""Only fixtures. Never load production credentials."""
import os
import time
import unittest
from unittest.mock import patch
from api import fsc


class PrivateFsc(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{'FSC_PAIR_SECRET':'a'*64,'FSC_API_KEY':'fixture'})
        env.start()
        self.addCleanup(env.stop)

    def test_cookie_boundary(self):
        self.assertFalse(fsc.owner(''))
        token=fsc.cookie()
        self.assertIn('Secure; HttpOnly; SameSite=Lax',token)
        self.assertTrue(fsc.owner(token))
        self.assertFalse(fsc.owner(fsc.cookie(True)))
        payload=f'{int(time.time())}.'+'0'*48
        claim=payload+'.'+fsc.sign('link',payload)
        self.assertTrue(fsc.valid(claim,'link',60))
        self.assertFalse(fsc.valid(claim,'session',fsc.LIFE))
        self.assertFalse(fsc.valid(claim[:-1]+'x','link',60))
        with patch('time.time',return_value=time.time()+61):
            self.assertFalse(fsc.valid(claim,'link',60))
        with patch('time.time',return_value=time.time()+fsc.LIFE+1):
            self.assertFalse(fsc.owner(token))
        with patch.dict(os.environ,{'FSC_PAIR_SECRET':''}):
            self.assertFalse(fsc.owner(token))

    def test_catalog_and_bounds(self):
        args=dict(bond='KTB-04125-3109-0500',market='KTS',start='2026-09-11',end='2026-09-14')
        self.assertEqual(fsc.query(args)['endBasDt'],'20260915')
        for change in (dict(start='2026-08-10'),dict(bond='SYN-T01'),dict(market='*'),dict(url='unused')):
            with self.assertRaises(ValueError):
                fsc.query(args|change)

    def test_allowlisted_response(self):
        row=dict(itmsNm='국고04125-3109',mrktCtg='KTS',isinCd='KR0000000005',basDt='20260911',unused='hidden')
        reply=dict(header=dict(resultCode='00'),body=dict(totalCount=1,pageNo=1,items=dict(item=row)))
        params=dict(mrktCtg='KTS',likeItmsNm='04125-3109',beginBasDt='20260911',endBasDt='20260915')
        with patch.object(fsc,'retrieve',return_value=reply):
            self.assertNotIn('unused',fsc.collect(params)[0])
            reply['body']['pageNo']=2
            with self.assertRaises(ValueError):
                fsc.collect(params)
