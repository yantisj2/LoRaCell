# Copyright (c) 2026 Jonathan Yantis. MIT.
import unittest
from dataclasses import replace
from unittest.mock import patch

import loracell_highway as h


class Corridor(unittest.TestCase):
    def setUp(self):
        self.c = h.Case(81504,'park','three',120)
        self.d = h.Driver(self.c,0,779)

    def test_motion(self):
        d = self.d
        d.start = 0
        delta = h.circular(d.position(0),d.position(1),d.length)
        self.assertAlmostEqual(delta,120/3.6*10)
        self.assertEqual(d.position(0),d.position(d.travel))
        self.assertEqual(d.position(d.travel+1),d.position(d.travel+71))
        self.assertEqual(d.position(d.travel+73),d.position(1))
        self.assertLess(h.powers('LR',12000),h.powers('LR',6000))

    def test_admission(self):
        d = self.d
        d.start = 0
        a,b = tuple(self.c.sites)[:2]
        stop = h.STOPS[0]
        self.assertIsNone(d.select(1,None))
        d.values = {a:(0,-98,1),b:(0,-95,2),stop:(0,-60,3)}
        self.assertIsNone(d.select(1,a))
        self.assertEqual(d.select(1,None),b)
        self.assertIsNone(d.select(7,None))
        d.values = {a:(d.travel+4,-90,3),stop:(d.travel+4,-60,2)}
        self.assertIsNone(d.select(d.travel+5,a))
        self.assertEqual(d.select(d.travel+6,a),stop)
        d.values = {a:(d.cycle-1,-90,3),stop:(d.cycle-1,-60,2)}
        self.assertEqual(d.select(d.cycle,stop),a)

    def test_scans_and_fading(self):
        a,b = self.d,h.Driver(replace(self.c,layout='six'),0,779)
        self.assertEqual(a.scan(0,0,1,a.sites),0)
        self.assertFalse(a.values)
        b.scan(0,0,1,b.sites)
        for t in range(1,46):
            for d in a,b:
                self.assertLessEqual(d.scan(t,2,.05,d.sites),3)
        self.assertTrue(a.values)
        for i in a.values:
            self.assertEqual(a.values[i],b.values[i])

    def test_guard(self):
        for role in ('LR','MR'):
            busy = [(a+j*h.STEP,a+j*h.STEP+2*h.win.F) for a in (h.win.UP,h.win.DOWN) for j in (0,1)]
            slots = h.appointments(role,1474448,busy,2)
            intervals = sorted(busy+[(at,at+n*w) for at,k,j,n,w in slots])
            self.assertLessEqual(intervals[-1][1],9700000)
            self.assertTrue(all(x[1]<=y[0] for x,y in zip(intervals,intervals[1:])))
        self.assertLessEqual(9700000+3*(h.BEACON+h.GUARD),h.B)
        with self.assertRaises(ValueError):
            h.appointments('LR',9400000,[],2)

    def test_reject_mismatched_profile(self):
        with patch.object(h.pilot,'FIXED_POLICY','pilot'), self.assertRaises(ValueError):
            h.settings()
        with patch.object(h.pilot,'DEFAULT',h.pilot.DEFAULT.with_name('shared.json')), self.assertRaises(ValueError):
            h.settings()

    def test_packet_path(self):
        # Real radio, queue and ledger checks, stopped early for the test suite.
        def short(m):
            base(m)
            m.stop = m.first+36
        def verify(m,name,seed):
            self.assertTrue(m.counters_road['contacts'])
            self.assertTrue(m.counters_road['ids'])
            self.assertTrue(m.log_roam['access_tx'])
            self.assertFalse(m.study['fast_requests'])
            self.assertEqual(len(m.residents),352)
            self.assertEqual(m.road_shapes,set(range(18)))
            self.assertIsInstance(m.router.up[0].custody,h.Swift)
            for skip in (h.win.ACCESS+h.STEP,h.DL+h.STEP,h.win.UP+h.STEP,h.win.DOWN+h.STEP):
                with self.subTest(skip=skip), self.assertRaises(AssertionError):
                    h.verify_calendar(m,[e for e in m.events if e[2]!=skip])
            # The MR hub also uses DL, with its own cached return index.
            self.assertNotEqual(m.dl_pos.get(('MR',h.DL)),0)
            self.assertTrue(all(sum(u in m.residents for u in m.users[i])==4 for i in m.macros))
        base = h.Highway.install
        with patch.object(h.Highway,'install',short):
            h.run(replace(self.c,layout='infill'),score=verify)

    def test_preference_is_soft(self):
        c = replace(self.c,policy='prefer')
        d = h.Driver(c,0,779)
        site = next(iter(c.sites))
        d.values = {site:(5,-80,2)}
        self.assertEqual(d.select(6,None),site)
        stop = h.STOPS[d.stop]
        d.values[stop] = (5,-85,2)
        self.assertEqual(d.select(6,site),stop)
        d.case = replace(c,policy='open')
        self.assertIsNone(d.select(6,site))
        self.assertTrue(d.stationary)

    def test_crowded_access(self):
        # With no handset-specific grants, two decoded contenders lose
        # the open position and neither is allowed to skip the proof.
        from types import SimpleNamespace
        from collections import Counter
        from unittest.mock import Mock
        u,v = 1,2
        moves = [h.op.Move(x,8,9,0,1) for x in [u,v]]
        power = [0.,-90.,-80.]
        m = SimpleNamespace(tick=10,first=0,block={u,v},home={1:8,2:8},
            drivers={x:self.d for x in [u,v]},log_roam=Counter(),counters_road=Counter(),
            radio=SimpleNamespace(power=power),local_pending={u:[],v:[]},
            access_rng=h.Random(15),beacon=Mock(),decode_sf10=lambda x:True,address_len=lambda x:3)
        h.Highway.contact_window(m,9,10*h.B,724640,[moves,[]])
        m.beacon.assert_called_once_with(9)
        self.assertEqual(m.counters_road['collided'],2)
        self.assertEqual(power,[0.,-90.,-80.])
        self.assertTrue(all(q.state=='request' and q.due>10*h.B for q in moves))

    def test_duplicate_limit(self):
        from collections import Counter
        from types import SimpleNamespace
        index = {i:100 for i in range(64)}
        m = object.__new__(h.Highway)
        m.__dict__.update(home={1:8},at_site={1:set(index)},expiring={1:index},
                            counters_road=Counter(),dedup_peak=64)
        item = SimpleNamespace(serial=70,expires=150)
        with patch.object(h.sf.Fallback,'last_hop') as deliver:
            h.Highway.last_hop(m,item,1,8,99)
            deliver.assert_not_called()
            self.assertEqual(m.counters_road['dedup_full'],1)
            self.assertEqual(len(index),64)
            index[40] = 99
            h.Highway.last_hop(m,item,1,8,99)
            deliver.assert_called_once()
            self.assertNotIn(40,m.at_site[1])
            self.assertEqual(len(index),64)

    def test_alarm_slots(self):
        for role in ('MR','LR'):
            slots = h.appointments(role,1548176,[],2)
            self.assertEqual([k for at,k,j,n,w in sorted(slots) if k in ("map","rescue")],
                             ['map','rescue','rescue','rescue'])
            for at,k,j,n,w in slots:
                if k=='rescue':
                    self.assertEqual(w,h.fb.AIR+h.GUARD)
