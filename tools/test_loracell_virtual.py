# Copyright (c) 2026 Jonathan Yantis. MIT.
import json
from random import Random
import tempfile
import unittest

import loracell_virtual as v


class VirtualTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.lib=v.build(cls.tmp.name)
        cls.queue=v.controller.library(v.controller.build(cls.tmp.name))

    def test_budget_and_wrap(self):
        for n in (1,31,32,33,100,128,256,2048):
            fleet=v.Fleet(self.lib,n)
            self.assertEqual(fleet.size,8*n+8*((n+31)//32))
            self.assertFalse(fleet.select(v.PENDING))
            fleet.assign(1,n,2)
            for uid in range(1,n+1):
                self.assertEqual(uid,fleet.select(v.PENDING))
                self.assertTrue(fleet.accept(uid,1))
            self.assertEqual([fleet.select(v.ACTIVE) for _ in range(2*n)],list(range(1,n+1))*2)
            fleet.assign(1,n,0)
            self.assertEqual(fleet.select(v.ACTIVE),0)
        for n in (0,2049,-1):
            self.assertRaises(ValueError,v.Fleet,self.lib,n)

    def test_late_move_and_rejoin(self):
        f=v.Fleet(self.lib,10)
        f.assign(4,1,8)
        self.assertFalse(f.send(4))
        f.assign(4,1,8)
        self.assertTrue(f.accept(4,1))
        first=f.send(4)
        f.assign(4,1,2)
        self.assertEqual(f.seat(4).serving,8)
        f.assign(4,1,3)
        self.assertFalse(f.accept(4,2))
        self.assertTrue(f.accept(4,3))
        self.assertEqual(f.send(4),first+1)
        f.assign(4,1,0)
        self.assertFalse(f.send(4))
        f.assign(4,1,8)
        self.assertFalse(f.accept(4,1))
        self.assertTrue(f.accept(4,5))
        self.assertNotEqual(f.send(4)>>16,first>>16)
        f.seat(5).revision=65535
        self.assertRaises(ValueError,f.assign,4,2,9)
        self.assertEqual(f.seat(4).wanted,8)

    def test_bitmap_matches_scan(self):
        rng=Random(123)
        n=103
        f=v.Fleet(self.lib,n)
        current=[0]*n
        wanted=[0]*n
        cursor=[0,0]
        for _ in range(4000):
            uid=rng.randrange(n)
            wanted[uid]=rng.randrange(4)
            f.assign(uid+1,1,wanted[uid])
            if not wanted[uid]:
                current[uid]=0
            lane=rng.randrange(2)
            observed=f.select(lane)
            for j in range(n):
                i=(cursor[lane]+j)%n
                if (current[i]!=wanted[i] if lane else bool(current[i])):
                    self.assertEqual(observed,i+1)
                    cursor[lane]=(i+1)%n
                    if lane and rng.random()>.2:
                        self.assertTrue(f.accept(observed,f.seat(observed).revision))
                        current[i]=wanted[i]
                    break
            else:
                self.assertEqual(observed,0)

    def test_canonical_events(self):
        events=v.scenario(100,120)
        raw=b''.join(e.pack() for e in events)
        self.assertEqual(len(raw),56)
        self.assertEqual(events,v.decode(raw,100,120))
        for bad in [raw[:-1],raw*10,raw+raw,bytes(8),v.EVENT.pack(1,0,2,99,0)]:
            self.assertRaises(ValueError,v.decode,bad,100,120)
        self.assertRaises(ValueError,v.decode,raw,99,120)

    def test_tower_rows_and_missing_tail(self):
        rows=[json.dumps([0,'plan',{'field_bytes':50,'id':'abcd','beats':2}])]
        for j in range(91,120):
            fields=[0]*16
            fields[4:6]=[int(j!=91),int(j!=94)]
            rows.append(json.dumps([j,'H','L abcd '+str(j)+' '+' '.join(map(str,fields))]))
        self.assertEqual(list(v.prefix(rows[:-1],2)),[])
        self.assertEqual(list(v.prefix(rows,2)),[v.Beat(0x7ffe,0x3ffd)])
        self.assertRaises(ValueError,list,v.prefix(rows+rows[-1:],2))

    def test_five_second_direction_order(self):
        plan=dict(field_bytes=50,id='feed',beats=2,pattern='five')
        rows=[json.dumps([0,'plan',plan])]
        for j in range(1,30):
            fields=[0]*16
            fields[4:6]=[int(j==22),int(j==27)]
            rows.append(json.dumps([j,'H','L feed '+str(90+j)+' '+' '.join(map(str,fields))]))
        self.assertEqual(list(v.prefix(rows,2)),[v.Beat(1<<11,1<<12,True)])
        self.assertRaises(ValueError,v.radio_positions,dict(plan,pattern='unknown'))

    def test_five_second_budget(self):
        model=v.Exercise(self.lib,self.queue,12,[v.Event(0,'set',1,12,1)],1,admissions=3,parcels=5)
        calls=[]
        original=model.forward
        def trace(now,limit):
            calls.append((now,limit,model.stats['requests']))
            original(now,limit)
        model.forward=trace
        model.step(v.Beat(five=True))
        self.assertEqual(calls,[(0,3,0),(5000000,2,2)])
        self.assertEqual(model.report()['counts']['requests'],3)

    def test_grant_loss_and_overload(self):
        events=v.scenario(100,120)
        dry=v.run(self.lib,self.queue,100,events,[v.Beat(0,0)]*120)
        self.assertEqual(dry['counts']['active'],0)
        for copies in (1,4,16,100):
            stats=v.run(self.lib,self.queue,100,events,[v.Beat()]*120,copies=copies)['counts']
            self.assertEqual(stats['active'],100)
            self.assertEqual(stats['roams'],50)
            self.assertEqual(stats['peak'],192)
            self.assertGreater(stats['rejected'],0)
            self.assertGreater(stats['reset_loss'],0)
            self.assertEqual(stats['observed_ul'],1800)
