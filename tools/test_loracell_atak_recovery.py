# MIT. Tests for the offline two-radio experiment.
from collections import Counter
from types import SimpleNamespace
import unittest

from loracell_atak_recovery import Pipeline, ScheduledPipe, Overlap, BASE_TRAVEL, S, STEP, m, w
from loracell_atak_burst import EdgePipe, checkin_turns, owner


class Recovery(unittest.TestCase):
    def test_timing(self):
        for v in 'BC':
            cal = Pipeline(v)
            self.assertGreater(cal.slack,60000)
            for t in range(3):
                for j in (1,3):
                    up,down = (cal.trunk(t*2,j,d) for d in (True,False))
                    self.assertGreaterEqual(down-up,cal.tr+300000)
                    last = max(at for at,k,i,n in cal.events
                               if k=='ul' and i//2==t and n==j//2)
                    self.assertGreaterEqual(up,last+w.rf(9,64)+35000)
            for frame in (cal.events,checkin_turns(cal)):
                for t in range(3):
                    stop = 0
                    for at,kind,i,j in frame:
                        if (kind in ('dl','grant') and i==t) or (kind=='ul' and i//2==t):
                            self.assertGreaterEqual(at,stop)
                            stop = at+{'dl':cal.dl,'ul':cal.ul,'grant':cal.grant}[kind]
                    self.assertLessEqual(stop,STEP-300000)

    def test_muster_preserves_positions(self):
        for v in 'BC':
            slots = checkin_turns(Pipeline(v))
            for i in range(6):
                tx = [j for _,kind,k,j in slots if kind=='ul' and i==k]
                self.assertEqual(sorted(tx),list(range(8)))
                owners = {owner(base,j) for base in (0,STEP) for j in tx if j not in (3,4,5)}
                self.assertEqual(owners,set(range(8)))

    def test_hold_uses_same_path_outside_transition(self):
        cal = Pipeline('C')
        for scene in ('route','stress'):
            old = BASE_TRAVEL(61305,scene,cal)
            new = Overlap(61305,scene,cal)
            self.assertEqual(old.crossings,new.crossings)
            saw = False
            for t,b in old.crossings.items():
                for j in range(4):
                    self.assertFalse(old.feeder(2*b,t,7,j,True))
                    saw |= new.feeder(2*b,t,7,j,True)
                    for dt in (-STEP,30*S):
                        self.assertEqual(new.feeder(2*b,t+dt,7,j,True),old.feeder(2*b,t+dt,7,j,True))
            self.assertTrue(saw)

    def test_no_receipt_or_copy_without_ack(self):
        pipe = EdgePipe(Counter())
        f = SimpleNamespace(kind=w.CHAT,expiry=100*S)
        p = pipe.link.insert([f],72,0)
        self.assertIsNone(pipe.pack(100000,None)[0])
        self.assertIs(pipe.pack(400000,None)[0],p)
        self.assertIsNone(pipe.pack(800000,None)[0])
        self.assertIn(p.seq,pipe.link.pending)
        pipe.link.hear(p,S)
        self.assertIn(p.seq,pipe.link.pending)
        pipe.link.confirm(pipe.link.report(S))
        self.assertFalse(pipe.link.pending)

    def test_repair_priority_and_expiry(self):
        pipe = ScheduledPipe(Counter())
        regular = SimpleNamespace(kind=w.FIX,expiry=10*S)
        urgent = SimpleNamespace(kind=w.HELP,expiry=10*S)
        pipe.link.insert([regular],72,0)
        packet = pipe.link.insert([urgent],72,200000)
        self.assertIs(pipe.pack(3*S,None)[0],packet)
        self.assertIsNone(pipe.pack(10*S,None)[0])
