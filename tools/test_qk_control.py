"""Regression checks for control recovery and bounded relay custody. MIT, Jonathan Yantis."""
from collections import Counter
import unittest

import qk_control as q


class GrantTest(unittest.TestCase):
    def test_wire_budget(self):
        for role,limit in [('SR',12),('MR',3),('LR',3)]:
            self.assertEqual(q.compact_bytes(role,[0]*4),104 if role=='SR' else 99)
            size = q.compact_bytes(role,[limit]*4)
            self.assertLessEqual(size,q.FULL[role])
            with self.assertRaises(ValueError):
                q.compact_bytes(role,[1,2,0,limit+1])
            with self.assertRaises(ValueError):
                q.compact_bytes(role,[0,0,0])

    def test_snapshot_needs_current_authenticated_context(self):
        self.assertTrue(q.usable(7,7,False,True,True,True))
        self.assertFalse(q.usable(7,8,False,True,True,True))
        self.assertTrue(q.usable(None,8,True,True,True,True))
        for full in (True,False):
            for missing in range(3):
                checks = [True]*3
                checks[missing] = False
                self.assertFalse(q.usable(7,7,full,*checks))

    def test_same_trace_with_missed_refresh(self):
        def run(period):
            s = q.conv.scenario('hot','double',1710,simulation=q.Control)
            s.first = 18*360
            s.stop = s.first+120
            s.configure('all',3,6,.05,period)
            return s.run().summary()
        full,compact = run(1),run(6)
        self.assertEqual(full.waits,compact.waits)
        self.assertEqual(full.lat,compact.lat)
        self.assertEqual(full.stats['weak_eligible'],compact.stats['weak_eligible'])
        self.assertGreater(full.stats['grant_us'],compact.stats['grant_us'])
        self.assertGreater(compact.stats['challenges'],0)
        self.assertEqual(compact.stats['decoded_blocked'],0)
        self.assertEqual(compact.stats['muted'],0)


class CustodyTest(unittest.TestCase):
    def test_ack_loss_does_not_release_or_duplicate(self):
        link = q.Custody()
        p = link.insert([],48,0)
        self.assertTrue(link.hear(p,700))
        self.assertEqual(link.report(699),[])
        self.assertEqual(link.report(700),[0])
        # The ACK was transmitted but lost. The sender still owns this parcel.
        self.assertIsNone(link.due(q.b.BEAT))
        self.assertIs(link.due(2*q.b.BEAT),p)
        self.assertFalse(link.hear(p,2*q.b.BEAT+700))
        self.assertTrue(link.dirty)
        link.confirm(link.report(3*q.b.BEAT))
        self.assertFalse(link.pending)

    def test_window_bounds_even_with_holes(self):
        link = q.Custody()
        for i in range(q.WINDOW):
            p = link.insert([],48,100)
            if i:
                link.hear(p,200)
        link.confirm(link.report(300))
        with self.assertRaises(ValueError):
            link.insert([],48,400)
        link.hear(link.pending[0],500)
        link.confirm(link.report(600))
        self.assertEqual(link.insert([],48,700).seq,q.WINDOW)

    def test_unneeded_status_goes_silent(self):
        s = q.Control.__new__(q.Control)
        s.a = type('Settings',(),dict(ble_Bps=8000,trunk_loss=0.))()
        s.frame = dict(parcel_bytes={0:216,5000000:216})
        s.sites = dict(SR=[1])
        s.bridge = type('Bridge',(),dict(parent={1:0}))()
        s.peer = {(0,1):q.Custody(),(1,0):q.Custody()}
        s.turns,s.stats,s.air = Counter(),Counter(),Counter()
        s.repeat_status = Counter()
        s.links = {(0,1):[],(1,0):[]}
        s.guard = 30000
        s.heartbeat = 6
        s.policy = 'batch'
        s.link = q.random.Random(178)
        s.tick = 1
        s.peer[1,0].last_tx = 0
        reverse = s.peer[0,1]
        reverse.hear(reverse.insert([],48,0),100)
        s.trunk('SR>',q.b.BEAT,133000)
        self.assertEqual(s.stats['muted'],1)
        self.assertEqual(s.air[1],0)
        self.assertTrue(reverse.pending)
        s.trunk('SR>',q.b.BEAT+5000000,133000)
        self.assertFalse(reverse.pending)
        self.assertEqual(s.stats['empty_ack'],1)
        self.assertEqual(s.air[1],q.b.q.rf(7,24))
        s.tick = 7
        s.trunk('SR>',7*q.b.BEAT,133000)
        self.assertEqual(s.stats['empty_other'],1)

        # The quiet policy spends four return opportunities after new
        # custody, even if the very first status reaches the peer.
        s.policy = 'quiet'
        s.tick = 8
        reverse.hear(reverse.insert([],48,7*q.b.BEAT),7*q.b.BEAT+100)
        for i in range(5):
            s.tick = 8+i//2
            s.trunk('SR>',s.tick*q.b.BEAT+(i%2)*5000000,133000)
        self.assertEqual(s.stats['empty'],6)
        self.assertEqual(s.stats['muted'],2)
        self.assertFalse(reverse.pending)


if __name__=='__main__':
    unittest.main()
