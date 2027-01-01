# Copyright (c) 2026 Jonathan Yantis. MIT.
from dataclasses import replace
import unittest
from unittest.mock import patch

import loracell_capacity_ads as a

h,p = a.h,a.public


class PublicLoad(unittest.TestCase):
    def test_wire(self):
        legacy = a.packet(8,260,None)
        self.assertIsNone(p.pressure(legacy))
        for network in (0,255,256,511):
            fields = list(p.FRAME.unpack(legacy))
            fields[2] = network
            base = p.FRAME.pack(*fields)
            for pressure in range(4):
                wire = p.advertise(base,pressure)
                self.assertEqual(p.decode(base),p.decode(wire))
                self.assertEqual(len(wire),18)
                self.assertEqual(h.rf(8,len(wire)),27776)
                self.assertEqual(p.pressure(wire),pressure)
                self.assertEqual(p.request(wire,'invite',None,4,0),0)
                with self.assertRaises(ValueError):
                    p.decode(wire[:2]+bytes([wire[2]|8])+wire[3:])
        for bad in (-1,4,False):
            with self.assertRaises(ValueError):
                p.advertise(legacy,bad)

    def test_levels(self):
        self.assertEqual([a.level(n,12,0) for n in (0,8,10,12)],[0,1,2,3])
        self.assertEqual(a.level(0,12,.95),2)
        self.assertEqual(a.level(0,12,.84),1)

    def test_scheduled(self):
        self.assertLessEqual(p.LAUNCH+p.ERROR+p.AIR+p.SWITCH,p.CLOSE)
        self.assertEqual(p.OPEN+3*100000,h.B)
        for gap in a.INTERVALS:
            for sites in a.SR,a.LR:
                for t in range(12):
                    slots = [a.broadcast(i,t,gap) for i in sites]
                    used = [j for j in slots if j is not None]
                    self.assertEqual(len(set(used)),len(used))
                    self.assertTrue(all(j in range(3) for j in used))
                for i in sites:
                    expected = 4 if i in a.SR else 120//gap
                    self.assertEqual(sum(a.broadcast(i,t,gap) is not None for t in range(12)),expected)


class Handset(unittest.TestCase):
    def setUp(self):
        self.c = a.Trial(81504,'park','three',120,mode='guard',cap=12)
        self.d = a.Mobile(self.c,8,779)

    def test_does_not_follow_unheard_capacity(self):
        d = self.d
        i,j = a.LR[:2]
        self.assertFalse(d.listen(0,1,{i:a.packet(i,0,0)},0,1,0))
        self.assertIsNone(d.select(1,None))
        d.saved = {i:(3,-89,3,3),j:(3,-91,2,0)}
        d.values = {i:(3,-89,3),j:(3,-91,2)}
        self.assertEqual(d.select(4,None),j)
        self.assertIsNone(d.select(4,i))
        self.assertIsNone(d.select(10,None))
        d.case = replace(self.c,mode='load')
        self.assertEqual(d.select(4,i),j)

    def test_guard_can_exit_poor_link(self):
        d = self.d
        i,j = a.LR[:2]
        d.previous,d.activated = j,2
        d.values = {i:(3,-100,3),j:(3,-90,3)}
        d.saved = {k:(*v,0) for k,v in d.values.items()}
        self.assertIsNone(d.select(4,i))
        d.saved[i] = 3,-114,3,0
        d.values[i] = 3,-114,3
        self.assertEqual(d.select(4,i),j)

    def test_packet_path(self):
        base = a.Fleet.install
        def short(m):
            base(m)
            m.stop = m.first+45
        def verify(m,name,seed):
            self.assertTrue(m.counters_road['ids'])
            self.assertEqual(m.ad_counts['ads'],45)
            self.assertFalse(m.study['fast_requests'])
            self.assertEqual(len(m.pairings),192)
            self.assertEqual(len({h.op.visitor(g[0],m.guests) for g in m.pairings}),20)
            self.assertTrue(m.dedup_peak<=64)
        with patch.object(a.Fleet,'install',short):
            h.run(self.c,a.Fleet,verify)
