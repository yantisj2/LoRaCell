# Copyright (c) 2026 Jonathan Yantis. MIT.
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

import loracell_booked as b


class CalendarTests(unittest.TestCase):
    def test_separate_windows(self):
        self.assertEqual(b.STATUS,60784)
        self.assertEqual(b.BLOCK,263072)
        self.assertEqual(b.SHORT,83824)
        self.assertLessEqual(b.t.tr.rf(9,88)+b.GUARD,b.BLOCK-b.SHORT)
        self.assertGreater(b.t.tr.rf(9,96)+b.GUARD,b.BLOCK-b.SHORT)
        self.assertLessEqual(2*b.ACCESS,b.BLOCK-b.STATUS)
        self.assertLess(2*b.GROW,130048)

    def test_only_defer_redundant_empty_reports(self):
        q=NS(last=0,reports=2)
        rev=NS(custody=NS(dirty=False))
        self.assertTrue(b.defer_status(q,rev,1))
        self.assertFalse(b.defer_status(q,rev,60*b.waves.S))
        q.reports=3
        self.assertFalse(b.defer_status(q,rev,1))
        q.reports=1
        rev.custody.dirty=True
        self.assertFalse(b.defer_status(q,rev,1))

    def test_known_sf7_rendezvous_after_lost_announcement(self):
        router=b.Paced.__new__(b.Paced)
        router.hub=set()
        router.mute_first=True
        router.signal=None
        router.discard=False
        q=NS(reports=0)
        self.assertEqual(router.select(1,0,0,q,True,'link',0),7)
        self.assertIsNone(router.signal)
        self.assertEqual(router.select(1,1,0,q,True,'link',0),9)
        self.assertTrue(router.discard)
        self.assertEqual(router.select(1,12,0,q,True,'link',0),7)
        self.assertEqual(router.signal,1)

    def test_predictions_independent_of_payload(self):
        for mode,n in [('book',3),('halfbook',6),('lease',3),('renew',3),('wide',1)]:
            self.assertEqual([b.calendar(mode,i) for i in range(12)].count('anchor'),n)
            self.assertEqual(b.calendar(mode,0),b.calendar(mode,720))
        self.assertEqual(set(b.calendar('fixed',i) for i in range(12)),{'split'})

    def test_loss_and_refresh(self):
        self.assertTrue(b.request('lease',0,False))
        self.assertFalse(b.request('lease',2,True))
        self.assertTrue(b.request('renew',2,True))
        self.assertFalse(b.request('renew',2,False))
        for i in range(12):
            self.assertFalse(b.request('wide-loss',720+i,True))
        self.assertTrue(b.request('wide-loss',732,False))
        self.assertFalse(b.request('lost',720,False))

    def test_full_repeat_and_anchors(self):
        run=b.ex.shared.run_model
        with patch.object(b.ex.shared,'run_model',lambda *a:run(*a,beats=19)), \
                patch.object(b,'score',lambda m:dict(sample=m)):
            for g,mode in [('ring','book'),('line','wide'),('star','renew')]:
                m=b.trial((mode,g,'half',24,61305))['sample']
                self.assertEqual(m.test.boards,28)
                self.assertEqual(len(m.router.links),16)
                self.assertEqual(m.router.offset,0)
                for events,pos in m.compiled.values():
                    self.assertEqual(len(pos),19)
                    self.assertEqual(sum(w==b.BLOCK for k,r,x,n,w in events),4)
                    self.assertLessEqual(max(x+n*w for k,r,x,n,w in events),9700000)
                    self.assertEqual(len({x for k,r,x,n,w in events if k=='R'
                                          and r[:2]==('launch','SR')}),2)

    def test_reject_duplicate_and_incomplete_comparisons(self):
        r=dict(calendar='fixed',seed=1,graph='line',members=24,load='half',
               scored_hours=2,scheduled9=23040)
        for key in b.METRICS+('deaf','sf9_n','sf7_n','status9_us','selected'):
            r.setdefault(key,0)
        with self.assertRaisesRegex(ValueError,'Missing selective'):
            list(b.summarize([r]))
        with self.assertRaisesRegex(ValueError,'Inconsistent booked'):
            b.check(dict(r,deaf=1))
        with self.assertRaisesRegex(ValueError,'Duplicate trial'):
            list(b.summarize([dict(calendar='dual',seed=1,graph='line',members=24,load='half',
                                   scored_us=3,tx_us=5)]*2))


if __name__=='__main__':
    unittest.main()
