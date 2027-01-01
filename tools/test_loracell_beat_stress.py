# MIT. Copyright (c) 2026 Jonathan Yantis.
from collections import Counter,defaultdict
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from loracell_beat_stress import Quick, quarter, timers, t, S
from loracell_beat_guarded import spare, spread
from loracell_beat_report import protected

w = quarter.w


class BeatStress(unittest.TestCase):
    def test_fitted_calendars(self):
        # Exercise the real frame templates and occupancy audit before traffic.
        class Complete(Exception):
            pass
        for graph in ('ring','star','line'):
            shapes = set()
            def inspect(m):
                events,pos = quarter.calendar(m)
                m.events = events
                shapes.add(m.tick%18)
                slots = defaultdict(list)
                for k,r,a,n,d in events:
                    if k=='R' and r[0]==7:
                        for e,up,_,_,_ in r[1]:
                            slots[m.router.edges[e][0],up].append(a)
                for site in range(8,24):
                    for up in (True,False):
                        times = slots[site,up]
                        self.assertEqual(len(times),4)
                        self.assertEqual([y-x for x,y in zip(times,times[1:])],[quarter.STEP]*3)
                for site in (8,12):
                    for schedule in (spread,quarter.schedule):
                        aux = schedule(m,site)
                        self.assertEqual(Counter(r[2] for k,r,*_ in aux),dict(fix=4,mail=4,fan=4))
                        self.assertEqual([r[3] for k,r,*_ in aux if r[2]=='fix'],list(range(4)))
                        if schedule==spread:
                            for j in range(4):
                                self.assertEqual({r[2] for k,r,a,*_ in aux if a//quarter.STEP==j},
                                                 {'mail','fix','fan'})
                if len(shapes)==18:
                    raise Complete()
                return events,pos
            with patch.object(w,'calendar',inspect),self.assertRaises(Complete):
                w.trial(('light','5',graph,61305))

    def test_due_by_class(self):
        for step in (5*S,quarter.STEP):
            for typ,topic,delay in ((t.tr.DATA,'chat',2),(t.tr.GROUP,'regional',1),
                                    (t.tr.RECEIPT,'reply',2),(t.tr.DATA,'alarm',1)):
                link = Quick()
                link.step = step
                p = link.insert([(0,typ,90*S,(),SimpleNamespace(topic=topic))],72,0)
                self.assertIsNone(link.due(delay*step-1))
                self.assertIs(link.due(delay*step),p)
                link.hear(p,step)
                self.assertIs(link.due(delay*step),p)
                link.confirm(link.report(2*step))
                self.assertIsNone(link.due(3*step))

    def test_timers_use_authorization_frames(self):
        self.assertEqual(timers(5*S).reopen,(6,18,45,90))
        self.assertEqual(timers(quarter.STEP).reopen,(3,9,23,45))
        self.assertEqual(timers(quarter.STEP).probe,(5,12,23))
        self.assertEqual(timers(10*S),w.RECOVERY)

    def test_spare_preserves_traffic(self):
        q = SimpleNamespace(custody=Quick())
        def pick(at,normal=None):
            return spare(q,at,at,Counter(),5*S,lambda *args:normal)
        group = q.custody.insert([(0,t.tr.GROUP,30*S,(),None)],72,0)
        q.custody.insert([(0,t.tr.SENSOR,60*S,(),None)],72,0)
        self.assertIsNone(pick(5*S-1))
        self.assertIs(pick(5*S),group)
        self.assertEqual(pick(5*S,'new'),'new')
        self.assertIsNone(pick(30*S))

    def test_protection_counts_each_alarm(self):
        base = dict(alarm180=384,proof60=99,all_planned=100,fresh=99,samples=100,
                    regional60=99,regional_wanted=100)
        self.assertTrue(protected(dict(base,regional60=98),base))
        self.assertFalse(protected(dict(base,alarm180=383),base))
        self.assertFalse(protected(dict(base,regional60=97),base))
