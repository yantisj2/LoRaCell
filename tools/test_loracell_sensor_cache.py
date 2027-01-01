# Copyright (c) 2026 Jonathan Yantis. MIT.
from collections import Counter
from types import SimpleNamespace as NS
import unittest
import loracell_sensor_cache as c


class Label(unittest.TestCase):
    def test_modulo_timestamp_and_base(self):
        tag=c.label(127,65538,65520)
        self.assertEqual(len(tag),4)
        self.assertEqual(c.decode(tag,65539,127,65520),65538)
        for args in [(65537,127,65520),(65539,126,65520),(65539,127,None),
                     (65539,127,65519),(65557,127,65520),(131074,127,65520)]:
            self.assertIsNone(c.decode(tag,*args))
        self.assertIsNone(c.label(128,2,1))
        self.assertIsNone(c.label(1,300,44))
        self.assertIsNone(c.decode(tag[:2],65539,127,65520))

    def test_update_invalidates_both(self):
        e=c.Entry()
        self.assertTrue(e.update(10,3))
        e.first=e.last=10
        self.assertFalse(e.update(8,8))
        self.assertTrue(e.update(11,4))
        self.assertIsNone(e.first)
        self.assertIsNone(e.last)

    def test_timeout_restore_and_duplicate(self):
        epoch=c.START//c.B
        n=NS(last={9:c.Entry()},stats=Counter(),values={},fault='normal',seat={9:1},m=NS(home={9:4}))
        lane=c.Sender(n,4)
        def send(t,value=88):
            now=t*c.B
            n.values[9,now]=value
            n.last[9].update(t,value)
            p=lane.insert([(now,c.w.t.tr.SENSOR,now+180*c.S,(0,),(9,now))],48,now)
            lane.frame(p,now)
            return p
        base=send(epoch)
        self.assertTrue(lane.hear(base,c.START))
        self.assertIsNone(n.last[9].last)
        lane.confirm([base.seq])
        for dt in (6,12):
            p=send(epoch+dt)
            self.assertEqual(p.size,28)
            lane.sink.clear()
            when=(epoch+dt)*c.B
            self.assertFalse(lane.hear(p,when))
            self.assertEqual(lane.report(when),[])
            self.assertIs(lane.pending[p.seq],p)
            lane.frame(p,when+20*c.S)
            self.assertEqual(p.size,48)
            self.assertEqual(p.items[0][-1],(9,when))
            self.assertTrue(lane.hear(p,when+20*c.S))
            self.assertFalse(lane.hear(p,when+40*c.S))
            lane.confirm([p.seq])
        self.assertEqual(n.stats['disabled'],1)
        self.assertEqual(send(epoch+18).size,48)

    def test_mixed_parcel_excluded(self):
        n=NS(last={},stats=Counter(),seat={},m=NS(home={}))
        lane=c.Sender(n,4)
        p=lane.insert([(0,c.w.t.tr.SENSOR,1,(),(4,0)),(0,c.w.t.tr.RECEIPT,1,(),object())],96,0)
        lane.frame(p,0)
        self.assertEqual((p.size,p.tags),(96,{}))

    def test_trace_rates(self):
        self.assertEqual(c.traces()['occupancy'][1].count('1'),2684)
        self.assertEqual(c.traces()['air'][1].count('1'),28)
        self.assertNotIn('1',c.traces()['meter'][1])
