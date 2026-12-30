"""Offline tower availability tests. Copyright (c) 2026 Jonathan Yantis. MIT."""
import unittest
from unittest.mock import patch

import qk_infrastructure as h


def setup(case,rule):
    return h.conv.scenario('dense','double',1710,simulation=h.Incident).setup_incident(case,rule,'resident')


class Infrastructure(unittest.TestCase):
    def test_current_invitation_only(self):
        for seat in range(96):
            home=64+seat//3
            self.assertTrue(h.allowed(home,seat,True))
            self.assertTrue(h.allowed(96+seat//6,seat,True,six=True))
            self.assertFalse(h.allowed(96+seat//6,seat,False,six=True))
            self.assertFalse(h.allowed(96+seat//6,(seat+6)%96,True,six=True))
            self.assertTrue(h.allowed(128+seat,seat,True,guest=True))
            self.assertFalse(h.allowed(128+seat,seat,True))
            self.assertFalse(h.allowed(home,seat,True,guest=True))
            self.assertFalse(h.allowed(home,seat,False))
            self.assertFalse(h.allowed(home,(seat+3)%96,True))
            for code in (0,6,63,96,127,224,255):
                self.assertFalse(h.allowed(code,seat,True))
                self.assertFalse(h.allowed(code,seat,True,guest=True))

    def test_grant_budget(self):
        for role,cap,w,maxdown in [('SR',152,32,12),('MR',111,3,3),('LR',111,2,3)]:
            for n in range(w+1):
                for load in range(maxdown+1):
                    old,prior=h.frame.grant(role,[load]*4,n,True)
                    size,depth=h.grant_with_gate(role,[load]*4,n,True)
                    self.assertLessEqual(size,cap)
                    self.assertGreaterEqual(depth,1)
                    self.assertLessEqual(depth,prior)
                    if prior==depth:
                        self.assertEqual(size,old+1)

    def test_recovery_after_flapping(self):
        m=setup('flap','gated')
        m.feedback=[{} for _ in m.cells]
        for t in range(h.FAIL,h.RESTORE+13):
            m.tick=m.first+t
            m.advance_state()
            if t<h.RESTORE+12:
                self.assertFalse(m.usable)
                self.assertTrue(m.dark)
        self.assertTrue(m.usable)
        self.assertEqual(m.measure['opened'],1)
        self.assertEqual(len(m.waiting),96)
        self.assertEqual(m.measure['mr_attempts'],0)

    def test_cut_does_not_invent_ack(self):
        m=setup('radio','gated')
        m.feedback=[{} for _ in m.cells]
        i=next(iter(m.sick))
        edge=i,m.bridge.parent[i]
        link=m.peer[edge]
        parcel=link.insert([],24,0)
        link.hear(parcel,1)
        link.insert([],24,2)
        m.tick=m.first+h.FAIL
        m.advance_state()
        self.assertEqual(m.measure['cut_ack'],1)
        self.assertEqual(m.measure['cut_data'],1)
        self.assertEqual(m.stats['pending_ack'],1)
        self.assertEqual(m.stats['confirmed'],0)
        self.assertFalse(m.peer[edge].pending)

    def test_cold_tower(self):
        m=setup('join','signal')
        m.stop=m.first+36
        with patch.object(h.frame.packed,'grant_size',h.grant_with_gate):
            m.run().summary()
        h.audit(m)
        self.assertEqual(m.waiting,m.victims)
        self.assertFalse(m.attached)
        self.assertTrue(all(m.site_peak[i]==0 for i in m.sick))
        self.assertEqual(m.measure['mr_attempts'],0)
        self.assertEqual(m.measure['sr_admit'],0)
        self.assertEqual(m.stats['samples'],2*len(m.enrolled))

    def test_six_missed_grants(self):
        m=setup('loss','sixmiss')
        u=next(iter(m.victims))
        m.reopen=h.RESTORE+12
        for m.current in range(m.reopen,m.reopen+6):
            self.assertFalse(m.fresh(u))
            self.assertIsNone(m.home_slot(u))
        self.assertEqual(m.measure['sr_attempts'],0)
