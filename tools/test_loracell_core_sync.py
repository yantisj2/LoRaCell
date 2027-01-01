# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Consistency and fault checks for the two-copy planning study."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

import loracell_core_store as db
import loracell_core_sync as sync


class StorageChecks(TestCase):
    def test_alignment(self):
        for r in db.sizes():
            self.assertFalse(r['state'] % 4096)
            self.assertEqual(r['flash_free']+r['total_charged'],16*1024*1024)
            self.assertGreaterEqual(r['internal_free'],96*1024)

    def test_pressure(self):
        base = db.layout('combined',2048,766,1)
        self.assertEqual(base['state'],880*1024)
        self.assertTrue(base['core_psram_pass'] and base['flash_pass'])
        self.assertFalse(db.layout('combined',4096,766,1)['core_psram_pass'])
        self.assertFalse(db.layout('all',32767)['flash_pass'])

    def test_border_is_independent(self):
        self.assertEqual(db.layout('border',peers=511)['registry'],0)
        self.assertEqual(db.layout('core',clients=2048)['border'],0)

    def test_tombstone_and_fence(self):
        old=db.Image(5,((9,True),))
        new=db.Image(5,old.snapshot,((6,9,False),))
        self.assertEqual(db.recover([old,new],6),(6,{9:False}))
        with self.assertRaises(ValueError):
            db.recover([old,replace(new,sealed=False)],6)

    def test_interruptions(self):
        self.assertEqual(sum(r['cases'] for r in db.crashes()),2056)
        self.assertEqual(len(list(db.transfer_cases())),10)

    def test_silence_cannot_promote(self):
        self.assertFalse(db.Standby(3,10,5).promote(retired=False,authorized=True,epoch=4,
                                                   floor=10,policy=5,unlocked=True))


def trace():
    return dict(seed=1,free={'01':[sync.S,12*sync.S,24*sync.S],
                             '10':[5*sync.S,16*sync.S,28*sync.S]},wifi=[100,2000000])


class TransportChecks(TestCase):
    def test_no_opportunity_no_transfer(self):
        with self.assertRaises(ValueError):
            sync.Stream([],0,0,0)

    def test_shared_circuit(self):
        m=sync.Mirror(trace(),'01',loss=0)
        m.copy(2)
        self.assertEqual(m.stats['frames'],3)
        self.assertEqual(m.stats['radio_us'],2*m.air+sync.ACK)
        self.assertGreater(m.end,16*sync.S)
        self.assertLess(m.end,17*sync.S)

    def test_lost_durable_ack(self):
        m=sync.Mirror(trace(),'01',loss=3)
        m.edges[0][0].noise = Mock()
        m.edges[0][0].noise.random.return_value = .5
        m.edges[0][1].noise = Mock()
        m.edges[0][1].noise.random.side_effect = [0,.5]
        m.copy(1)
        self.assertEqual(m.stats['sent_rows'],1)
        self.assertEqual(m.stats['queries'],1)
        self.assertEqual(m.stats['frames'],4)
        self.assertGreater(m.end,120*sync.S)

    def test_bitmap_resends_only_missing(self):
        m=sync.Mirror(trace(),'01',loss=3)
        m.edges[0][0].noise = Mock()
        m.edges[0][0].noise.random.side_effect = [0,.8,.8]
        m.edges[0][1].noise = Mock()
        m.edges[0][1].noise.random.return_value = .5
        m.copy(2)
        self.assertEqual(m.stats['sent_rows'],3)
        self.assertEqual(m.stats['frames'],5)

    def test_wifi_buffer_exhaustion_defers_commit(self):
        m=sync.Mirror(trace(),'wifi')
        m.rng=Mock()
        m.rng.random.side_effect=[0,0,.5,0,0,.5,.5]
        m.copy(1)
        self.assertEqual(m.stats['wifi_attempts'],7)
        self.assertEqual(m.stats['retries'],1)
        self.assertGreater(m.end,2*sync.S)
        self.assertEqual(m.stats['radio_us'],0)

    def test_cannot_merge_overfull_batch(self):
        m=sync.Mirror(trace(),'wifi')
        with self.assertRaises(ValueError):
            m.copy(9,9)

    def test_slot_reuse(self):
        stream=sync.Stream([1,2,3],0,0,sync.S)
        self.assertEqual(stream.send(0),(1,True))
        self.assertEqual(stream.send(1),(sync.PERIOD+1,True))
