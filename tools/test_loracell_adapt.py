# Copyright (c) 2026 Jonathan Yantis. MIT.
import unittest
from collections import Counter
from types import SimpleNamespace as NS
from unittest.mock import patch

import loracell_adapt as sim


class FeederTests(unittest.TestCase):
    def test_only_prior_unacknowledged_first_attempts_count(self):
        link=sim.Link()
        link.pending.append((0,30))
        link.update(1,{30:object()},24)
        self.assertEqual(link.samples,0)
        link.update(2,{},24)
        self.assertEqual((link.samples,link.missed),(1,0))
        link.pending.append((3,31))
        link.update(5,{31:object()},24)
        link.update(6,{31:object()},24)
        self.assertEqual((link.samples,link.missed),(2,1))
        self.assertFalse(link.robust)

    def test_clock_sample_floor_and_hysteresis(self):
        link=sim.Link(samples=23,missed=6)
        self.assertIsNone(link.update(720,{},24))
        self.assertFalse(link.robust)
        link.samples=25
        link.update(800,{},24)
        self.assertFalse(link.robust)
        self.assertEqual(link.update(1440,{},24),(25,6))
        self.assertTrue(link.robust)
        link.samples,link.missed=25,5
        link.update(2160,{},24)
        self.assertTrue(link.robust)
        link.samples,link.missed=25,4
        link.update(2880,{},24)
        self.assertFalse(link.robust)

    def test_receiver_has_time_for_one_format_only(self):
        self.assertGreaterEqual(sim.OFFSET,2*sim.ex.GUARD)
        self.assertLessEqual(sim.OFFSET+2*sim.ex.ACCESS,sim.ex.ROBUST)
        self.assertLessEqual(sim.OFFSET+sim.t.tr.rf(7,104)+sim.ex.GUARD,sim.ex.ROBUST)
        self.assertEqual(sim.t.tr.rf(9,104)+sim.ex.GUARD,sim.ex.ROBUST)

    def test_failed_announcement_does_not_switch_hub(self):
        router=sim.Router.__new__(sim.Router)
        router.signal=9
        router.hub=set()
        router.measure=Counter()
        router.m=NS(tick=sim.START//sim.B)
        router.offset=0
        router.discard=False
        with patch.object(sim.ex.Router,'parcel_reception',side_effect=[(1,1),(1,0),(1,0)]):
            router.parcel_reception(7,None,sim.ex.ROBUST)
            self.assertFalse(router.hub)
            router.signal=None
            router.discard=True
            self.assertEqual(router.parcel_reception(9,None,sim.ex.ROBUST),(1,1))
            self.assertEqual(router.measure['deaf'],1)
            router.signal=9
            router.discard=False
            router.parcel_reception(7,None,sim.ex.ROBUST)
            self.assertEqual(router.hub,{9})

    def test_only_eligible_payloads_switch(self):
        router=sim.Router.__new__(sim.Router)
        router.c=Counter()
        q=NS(custody=NS(seq=0))
        def choose(batch,turn=1,active=True):
            router.offset=0
            with patch.object(sim,'PACK',return_value=batch):
                sf=router.select(1,turn,0,q,active,'data',0)
                self.assertIs(sim.cached(q,0,0,router.c),batch)
                return sf,router.offset
        group=NS(items=[(0,sim.t.tr.GROUP,1,(),NS(topic='regional'))])
        data=NS(items=[(0,sim.t.tr.SENSOR,1,(),None)])
        self.assertEqual(choose(None),(7,sim.OFFSET))
        self.assertEqual(choose(data,0),(7,sim.OFFSET))
        self.assertEqual(choose(data),(9,0))
        self.assertEqual(choose(group,0),(9,0))
        self.assertEqual(choose(group,0,False),(7,sim.OFFSET))

    def test_packed_batch_consumed_once(self):
        q=NS(prepared=None)
        with patch.object(sim,'PACK',return_value=3) as prepare:
            self.assertIsNone(sim.cached(q,0,0,{}))
            self.assertEqual(sim.cached(q,1,1,{}),3)
            prepare.assert_called_once()

    def test_startup_and_all_compiled_beat_shapes(self):
        run=sim.ex.shared.run_model
        with patch.object(sim.ex.shared,'run_model',lambda *a:run(*a,beats=19)), \
                patch.object(sim,'score',lambda m:dict(sample=m)):
            for mode in ('open','link30','group24','data24'):
                m=sim.trial((mode,'line','half',24,61305))['sample']
                self.assertEqual(len(m.router.links),16)
                self.assertTrue(all(not link.robust for link in m.router.links.values()))
                self.assertTrue(any(link.samples>0 for link in m.router.links.values()))
                self.assertTrue(all(not hasattr(q,'prepared') for q in m.router.up))
                self.assertEqual(m.test.boards,28)

    def test_missing_airtime_baseline(self):
        with self.assertRaisesRegex(ValueError,'Missing paired reference'):
            sim.check([dict(calendar='dual',load='half',members=24,graph='ring',
                            seed=11,scored_us=5000,tx_us=9000)])


if __name__=='__main__':
    unittest.main()
