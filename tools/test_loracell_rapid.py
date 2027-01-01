# MIT. Copyright (c) 2026 Jonathan Yantis.
from collections import Counter
import unittest

from loracell_rapid import HALF, STEP, RADIOS, RapidCalendar, field


class RapidTiming(unittest.TestCase):
    def test_guards_and_half_duplex(self):
        for v in 'BCDE':
            c = RapidCalendar(v)
            self.assertEqual(c.paths, 1+3*(RADIOS[v]-1))
            self.assertEqual(c.slack, 4288)
            for resource, turns in c.used.items():
                ordered = sorted(turns)
                self.assertGreaterEqual(ordered[0][0], 275000)
                self.assertLessEqual(ordered[-1][1], STEP-300000)
                for (_, end), (at, _) in zip(ordered, ordered[1:]):
                    self.assertLessEqual(end, at, (v,resource))
            for t in range(3):
                for up in (False,True):
                    slots = [c.trunk(2*t,j,up) for j in range(4)]
                    self.assertEqual([a//HALF for a in slots],[0,0,1,1])
                    self.assertEqual(slots[2]-slots[0],HALF)

    def test_fixed_offers_and_access(self):
        original = field.Schedule(1,8)
        def positions(cal):
            return sorted((i,j) for _,kind,i,j in cal.events if kind=='ul' and 3<=j<=5)
        for v in 'BCDE':
            cal = RapidCalendar(v)
            self.assertEqual(positions(cal), positions(original))
            grants = [i for _,kind,i,_ in cal.events if kind=='grant']
            self.assertEqual(sorted(grants),list(cal.boards))
            counts = Counter((i,at//HALF) for at,kind,i,j in cal.events
                             if kind=='ul' and (j<3 or j==6))
            self.assertEqual(len(counts),12)
            self.assertEqual(sum(counts.values()),24 if v in 'DE' else 18)
            self.assertEqual(len(cal.fast_dl),12 if v=='D' else 0)
            self.assertEqual(len([e for e in cal.events if e[1]=='poll']),1)
