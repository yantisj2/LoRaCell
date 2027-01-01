# Copyright (c) 2026 Jonathan Yantis. MIT.
from collections import Counter
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from loracell_atak_overlap import BASE_TRAVEL, Limited, Measured, Overlap, Pipeline, S, m, w
from loracell_overlap_policy import CrossingPipe, Improved, PriorityPipe
from loracell_overlap_inputs import LEVELS


class GatewayStudy(unittest.TestCase):
    def test_cutoff_and_gap(self):
        cal = Pipeline('C')
        for scene,delay in [('route',10),('stress',30)]:
            mob = Limited(61305,scene,cal)
            for seconds in LEVELS:
                cal.seconds = seconds
                for start,t in mob.crossings.items():
                    for delta in (0,seconds*S-1,seconds*S,delay*S-1,30*S):
                        at = start+delta
                        held = 0<=delta<seconds*S
                        self.assertEqual(mob.holding(t,at),held)
                        for up in (True,False):
                            args = (2*t,at,7,1,up)
                            ref = Overlap if held else BASE_TRAVEL
                            self.assertEqual(mob.feeder(*args),ref.feeder(mob,*args))
                            if seconds*S<=delta<delay*S:
                                self.assertFalse(mob.feeder(*args))

    def test_repeat_budget(self):
        for src,expected in ((1,True),(2,False)):
            pipe = CrossingPipe(Counter())
            pipe.crossed = 0
            f = SimpleNamespace(src=src,kind=w.FIX,born=0,expiry=60*S)
            parcel = pipe.link.insert([f],72,0)
            self.assertEqual(pipe.pack(S//2,None)[1],expected)
            self.assertEqual(pipe.pack(S,None)[1],expected)
            self.assertIsNone(pipe.pack(2*S,None)[0])
            self.assertEqual(parcel.sent,0)
            self.assertIn(parcel.seq,pipe.link.pending)

    def test_second_pass_leader_priority(self):
        pipe = PriorityPipe(Counter())
        pipe.crossed = 0
        pipe.priority = True
        def fix(src):
            return SimpleNamespace(src=src,seq=1,kind=w.FIX,born=0,expiry=60*S)
        first = pipe.link.insert([fix(2)],72,0)
        for u in (3,4,5,6,9):
            pipe.add(fix(u),S)
        batch,retry = pipe.pack(3*S,None)
        self.assertFalse(retry)
        self.assertEqual(batch.items[0].src,9)
        self.assertEqual(batch.size,216)
        self.assertIs(pipe.pack(4*S,None)[0],batch)
        pipe.priority = False
        self.assertIs(pipe.pack(5*S,None)[0],first)
        self.assertEqual(len(pipe.link.pending),2)

    def test_grant_fits(self):
        cal = Pipeline('C')
        for t in range(3):
            at = [a for a,k,b,j in cal.events if b==t and k=='dl']
            self.assertEqual(at[2]-at[0],2*cal.dl)
            self.assertLessEqual(w.rf(9,160)+m.links.GUARD,at[2]-at[0])

    def test_point_repair(self):
        study = Improved.__new__(Improved)
        study.c,study.repairs = Counter(),{}
        study.points_enabled,study.handover = True,False
        study.echo = [w.Inbox(study.c)]
        study.board = lambda src: 0
        f = SimpleNamespace(src=1,kind=w.POINT,born=0,seq=7,expiry=180*S)
        with patch.object(Measured,'fanout'),patch.object(Measured,'prepare'):
            study.fanout(0,f,0)
            study.fanout(0,f,S)
            for t in (0,5,10,15,20,25,180):
                study.prepare(t*S)
                self.assertEqual(study.echo[0].take(t*S,2),[f] if t in (5,20) else [])
            self.assertFalse(study.repairs)
