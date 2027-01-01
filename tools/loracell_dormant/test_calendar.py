# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Exhaust full-cycle appointments independently of the 4h mixed-traffic views."""
import unittest
from collections import Counter,defaultdict
from unittest.mock import patch
from . import rotation as r
from . import mixed as mix

class Captured(Exception):pass

class Calendar(unittest.TestCase):
    def test_geometry_and_wrap(self):
        setup=mix.INSTALL
        def capture(m):
            setup(m)
            raise Captured(m)
        orig=r.Wheel.site_plan
        def expand(w,i,n):
            with patch.object(w,'end',r.START+8*r.H),patch.object(w.m,'first',(r.START-2*r.H)//r.B):
                orig(w,i,n)
        with patch.object(mix.Trial,'install',capture):
            with self.assertRaises(Captured) as cm:mix.b.trial(('paced','ring','half',104,61305))
            m=cm.exception.args[0]
        with patch.object(r.Wheel,'site_plan',expand):
            for mode,policy,loc in [('steady','four','edge'),('sync','four','edge'),('sync','four','flat'),
                                    ('sync','four','hub'),('sync','four','hot'),('sync','fenced','edge')]:
                w=r.Wheel(m,r.Config(32767,mode,policy,'district',loc))
                busy=defaultdict(set)
                visits=Counter()
                accepted=set()
                for tick,events in sorted(w.events.items()):
                    beat=tick%18
                    row=r.q.ROWS[beat]
                    for i,j,span,u,born,first,air in events:
                        self.assertTrue(417<=u<=32767 and w.site[u]==i)
                        self.assertTrue(born<=tick*r.B<born+8*r.H)
                        width=4 if i<4 else 8
                        seen=busy[i,tick%(18*160)]
                        self.assertLess(j+span,width)
                        self.assertLessEqual(air+30000,r.WIDTH[i>=4]*span)
                        for col in range(j,j+span):
                            owner=m.users[i][row*width+1+col]
                            self.assertNotIn(owner,m.enrolled)
                            self.assertNotIn(owner,m.reserve)
                            self.assertNotIn(col,seen)
                            seen.add(col)
                        visits[u]+=1
                        if first:
                            self.assertNotIn(u,accepted)
                            self.assertGreater(air,0)
                            accepted.add(u)
                self.assertEqual(len(visits)+w.c['no_seat'],32351)
                self.assertEqual(sum(visits.values()),w.c['cycle_checks'])
                self.assertLessEqual(max(visits.values()),6)
                self.assertEqual(accepted&w.offered.keys(),w.ages.keys())
    def test_no_space(self):
        epochs,lanes=r.lane_plan([(1,[1,2,3])],900,100,1,2)
        self.assertEqual(epochs,160)
        self.assertLessEqual(len(lanes[0])+2*len(lanes[1]),3)
    def test_limits(self):
        for n in (10000,20000,32767):
            for mode in ('edge','flat','hot','hub'):
                a=r.counts(n,mode)
                self.assertEqual(len(a),24)
                self.assertEqual(sum(a)+416,n)
        self.assertEqual(r.counts(32767,'hot')[4],4257)
if __name__=='__main__':unittest.main()
