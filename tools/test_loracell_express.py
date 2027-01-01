# Copyright (c) 2026 Jonathan Yantis. MIT.
from collections import Counter, deque
from types import SimpleNamespace as NS
import random
import unittest
from unittest.mock import patch

import loracell_express as ex


class ExpressTests(unittest.TestCase):
    def test_compiled_cycle(self):
        run=ex.shared.run_model
        with patch.object(ex.shared,'run_model',lambda *a:run(*a,beats=19)), \
             patch.object(ex,'score',lambda m:dict(sample=m)):
            for mode in ('both','sf9-shared'):
                for graph in ('star','line','ring'):
                    m=ex.trial((mode,graph,'eighth',24,61305))['sample']
                    self.assertEqual(m.mode,'mask')
                    self.assertEqual(m.test.boards,28)
                    self.assertGreaterEqual(len(m.compiled),4)
                    for events,pos in m.compiled.values():
                        rows=[r for k,r,x,n,w in events if k=='R' and r[0]=='part']
                        self.assertEqual(len(rows),4 if mode=='sf9-shared' else 0)
                        self.assertEqual(len(pos),19 if rows else 15)

    def test_copy_budget_and_correlated_outage(self):
        router=ex.Router.__new__(ex.Router)
        router.m=NS(profile=ex.PROFILES['shared'],gc=Counter())
        router.noise=random.Random(0)
        router.draw=random.Random(5)
        router.a=NS(loss=100)
        frame=NS(items=[(0,ex.t.tr.GROUP,0,(),NS(topic='regional'))],size=72)
        self.assertEqual(router.parcel_reception(7,frame,ex.FEEDER),(2,2))
        router.a.loss=0
        self.assertEqual(router.parcel_reception(7,frame,ex.FEEDER),(2,0))
        self.assertEqual(router.parcel_reception(9,frame,ex.ROBUST),(1,0))
        frame.items[0][-1].topic='weather'
        self.assertEqual(router.parcel_reception(7,frame,ex.FEEDER),(1,0))
        self.assertEqual(router.m.gc['paired'],2)

    def test_shorten_once_and_keep_fifo(self):
        q=NS(limit=104,custody=NS(seq=0),queue=[deque() for _ in ex.t.tr.COST],n=0)
        packet=NS(items=[(j,0) for j in range(3)],size=168)
        def build(*args):
            q.custody.seq=1
            return packet
        with patch.object(ex,'PACK',build):
            self.assertEqual(ex.pack(q,0,0,{}).size,72)
            self.assertEqual(ex.pack(q,1,1,{}).size,72)
        self.assertEqual(packet.items,[(0,0)])
        self.assertEqual(list(q.queue[0]),[(1,0),(2,0)])
        self.assertEqual(q.n,2)

    def test_flat_loss_keeps_core_and_outages(self):
        case=NS(cut=False,rf='poor')
        self.assertEqual(ex.flat_loss(case,0,1,9,0),3)
        self.assertEqual(ex.flat_loss(case,20,0,9,0),35)
        self.assertEqual(ex.ERASURE(case,20,0,9,0),10)
        self.assertEqual(ex.flat_loss(case,20,0,9,20),100)

    def test_missing_control(self):
        with self.assertRaisesRegex(ValueError,'Missing dual'):
            list(ex.summarize([dict(calendar='both',load='half',graph='ring',members=24,seed=1)]))


if __name__=='__main__':
    unittest.main()
