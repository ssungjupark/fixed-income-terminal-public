"""Isolated SQLite, synthetic regular bonds and marks only."""
from pathlib import Path
import sys,tempfile,unittest
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'desk'))
from services import db, portfolios,rv_book
from services.portfolio_models import Book
from engine.rv import Settings,Terms


class Tickets(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        original=db.DATABASE
        self.addCleanup(setattr,db,'DATABASE',original)
        db.DATABASE=Path(tmp.name)/'test.sqlite'
        db.initialize()
        self.order=dict(book_id=portfolios.create(Book(name='test'))['id'],signal='2026-01-05',gross=100000000,side=1)
        self.u={}
        for code,dv in [('A',2),('B',6)]:
            points={date(2026,1,i):dict(settle=date(2026,1,i),price=10000+i if code=='A' else 10000,
                    dv01=dv,gap=1,volume='100') for i in (5,6,7,8,9,12,13,14)}
            terms=Terms(date(2025,1,15),date(2025,1,15),date(2030,1,15),.04,2,'KTB_ISSUE_MODEL','KRW')
            self.u[code]=dict(terms=terms,isin=code,name=code,points=points)

    def run_order(self,**change):
        p=Settings(start='2026-01-05',end='2026-01-14',market='일반채권',a='A',b='B',paper=self.order|change)
        return rv_book.execute(p,self.u)

    def save(self,**kw):
        preview=self.run_order(**kw)
        return self.run_order(**kw,commit=True,token=preview['token'])['record']

    def test_atomic_pair_and_marks(self):
        t=self.save()
        self.assertEqual((t['entry'],t['long_face'],len(t['rows'])),('2026-01-07',75000000,1))
        with self.assertRaises(ValueError):self.save()
        self.order.update(ticket=t['id'],version=1)
        v=self.save(mark_day='2026-01-09')
        self.assertEqual(len(v['rows']),3)
        with self.assertRaises(ValueError):self.save()
        self.order.update(version=2)
        with self.assertRaises(ValueError):self.save(exit_signal='2026-01-08')
        closed=self.save(exit_signal='2026-01-09')
        self.assertEqual(closed['closed'],'2026-01-13')
        self.assertAlmostEqual(sum(r['daily'] for r in closed['rows']),closed['rows'][-1]['pnl'])
        self.assertEqual(closed['rows'][-1]['price_pnl'],45000)
        self.assertEqual(rv_book.read_all(),[closed])
        self.assertNotIn('long_price',closed)
        self.order.update(version=3)
        with self.assertRaises(ValueError):self.save()

    def test_reject_changed_inputs_and_synthetic_book(self):
        token=self.run_order()['token']
        with self.assertRaises(ValueError):self.run_order(commit=True,token=token,side=-1)
        with self.assertRaises(ValueError):self.save(book_id=portfolios.create(Book(name='bad',namespace='synthetic'))['id'])
        self.assertEqual(rv_book.read_all(),[])
