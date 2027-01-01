# Copyright (c) 2026 Jonathan Yantis. MIT.
import ctypes as ct
from tempfile import TemporaryDirectory
import unittest
from loracell_config import book
from loracell_dormant import run
from . import board as b
from .memory import roles

class PoolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.c=b.library(b.build(tmp.name))

    def test_policy(self):
        _,examples=book()
        pair=examples['controllers']
        self.assertEqual(b.plan(pair,{101:2048},[201]),{101:3,201:5,102:16,202:16})
        for invalid in ({101:2049},{101:-1},{102:2},{110:4}):
            with self.assertRaises(ValueError): b.plan(pair,invalid)
        with self.assertRaises(ValueError): b.plan(examples['onboard-sd'],{})
        self.assertTrue(all(j[4]==2048 for j in run.jobs(None,[1],0)))
        self.assertEqual(len(list(roles(self.c))),7)

    def test_reconfigure(self):
        c=self.c
        r=b.native.r
        p=b.Pools()
        base=b.ACCESS|b.METERS|b.LINK
        self.assertFalse(c.lc_apply(p,b.METERS,0,0,0))
        self.assertFalse(c.lc_apply(p,4096,0,0,0))
        self.assertTrue(c.lc_apply(p,base,0,b.FIXED_INTERNAL,b.FIXED_EXTERNAL))
        q=r.Queue.from_address(p.slot[4])
        slot=c.lc_put(q,r.Record(kind=0,token=42),0)
        addr=p.slot[1]
        self.assertFalse(c.lc_apply(p,0,b.ALL,0,0))
        m=ct.c_uint32.from_address(addr)
        m.value=300
        for _ in range(128):
            self.assertTrue(c.lc_apply(p,b.ALL,0,b.FIXED_INTERNAL,b.FIXED_EXTERNAL))
            self.assertFalse(c.lc_apply(p,base,0,0,0))
            self.assertTrue(c.lc_apply(p,base,b.ALL,0,0))
            self.assertEqual((p.slot[1],m.value,q.records[slot].token),(addr,300,42))
        self.assertEqual(c.lc_take(q,0),slot)
        self.assertTrue(c.lc_apply(p,0,base,0,0))
        self.assertFalse(any(p.slot))

    def test_overlap_and_floors(self):
        c=self.c
        p=b.Pools()
        i=b.SRAM-b.INTERNAL_RESERVE
        x=b.PSRAM_LIMIT-c.lc_pool_bytes(b.ALL)
        for a,d in [(i+1,x),(i,x+1)]:
            self.assertFalse(c.lc_apply(p,b.ALL,0,a,d))
            self.assertFalse(any(p.slot))
        self.assertTrue(c.lc_apply(p,b.ALL,0,i,x))
        self.assertTrue(c.lc_apply(p,b.LINK,b.ALL,i+1,x+1))
        old=p.slot[4]
        # A one-link swap needs two blocks until commit.
        self.assertFalse(c.lc_apply(p,b.LINK*2,b.LINK,i,b.PSRAM_LIMIT-b.LINK_BYTES))
        self.assertEqual((p.enabled,p.slot[4]),(b.LINK,old))
        self.assertTrue(c.lc_apply(p,0,b.ALL,i,x))
