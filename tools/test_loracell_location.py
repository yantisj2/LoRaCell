# Copyright (c) 2026 Jonathan Yantis. MIT.
from unittest import TestCase
import loracell_location as loc


class LocationTest(TestCase):
    def test_codec(self):
        for a,b in ((-90,-180),(90,180),(35.34,-82.42),(0,0)):
            payload=loc.fix(a,b,True,11)
            self.assertEqual(len(payload),8)
            x,y,moving,age=loc.decode(payload)
            self.assertLessEqual(abs(x-a),90/0xffffff+1e-12)
            self.assertLessEqual(abs(y-b),180/0xffffff+1e-12)
            self.assertEqual((moving,age),(True,20))
        for a,b in ((91,-180),(0,-181),(float('nan'),0)):
            self.assertRaises(ValueError,loc.fix,a,b)
        for invalid in (bytes(8),b'abc',bytes([17,255])+bytes(6)):
            self.assertRaises(ValueError,loc.decode,invalid)

    def test_policy_binding_expiry_and_revoke(self):
        raw=loc.fix(1,2)
        store=loc.Cache()
        write=dict(authorized=True,share=True)
        read=dict(requested=True,allowed=True)
        self.assertFalse(loc.Cache(loc.Policy(enabled=False)).accept(1,1,10,raw,**write))
        self.assertFalse(store.accept(1,1,10,raw,authorized=True,share=False))
        self.assertTrue(store.accept(1,1,20,raw,**write))
        self.assertFalse(store.accept(1,1,15,raw,**write))
        self.assertIsNone(store.attach(1,1,30,requested=False,allowed=True))
        self.assertIsNone(store.attach(1,1,30,requested=True,allowed=False))
        self.assertIsNone(store.attach(1,2,30,**read))
        self.assertEqual(store.attach(1,1,10819,**read)[1],20)
        self.assertIsNone(store.attach(1,1,10820,**read))
        self.assertTrue(store.accept(1,3,10821,loc.fix(1,2,True,20),**write))
        self.assertIsNotNone(store.attach(1,3,10860,**read))
        self.assertIsNone(store.attach(1,3,10861,**read))
        self.assertTrue(store.accept(1,4,10862,raw,**write))
        self.assertFalse(store.accept(1,4,10863,None,authorized=False,share=False))
        self.assertIsNotNone(store.attach(1,4,10863,**read))
        self.assertFalse(store.accept(1,4,10864,None,authorized=True,share=False))
        self.assertFalse(store.items)

    def test_capacity(self):
        self.assertRaises(ValueError,loc.Policy,capacity=101)
        cache=loc.Cache()
        for uid in range(1,102):
            cache.accept(uid,1,10,loc.fix(1,2),authorized=True,share=True)
        self.assertEqual(len(cache.items),100)
        self.assertNotIn(1,cache.items)
        self.assertEqual(cache.evictions,1)
        cache.purge(10810)
        self.assertFalse(cache.items)
        self.assertEqual(loc.ENTRY.size*100,2400)

    def test_grants_and_no_headroom(self):
        trace=dict(seed=11,graph='ring',events=[(0,0,34,-1),(100,0,34,6)])
        opts=dict(share=1,available=1,request=1,room=1,fresh=1,moving=0)
        a=loc.evaluate(trace,**opts)
        self.assertEqual((a['hit'],a['reused'],a['fixes']),(1,1,1))
        self.assertGreater(a['forward_us'],0)
        for k in ('share','available','room','fresh'):
            a=loc.evaluate(trace,**dict(opts,**{k:0}))
            self.assertFalse(a.get('hit'))
            self.assertFalse(a.get('client_us'))

    def test_map_loss_and_boot(self):
        a=loc.maps('ring',611,lanes=4,loss=0,miss=0,aligned=True)
        self.assertEqual(a['seen'][60]['serving'],416)
        self.assertEqual(a['seen'][1800]['full'],416)
        self.assertEqual(a['seen'][1800]['peer'],a['peers'])
        b=loc.maps('line',611,loss=1,miss=0)
        self.assertEqual(b['seen'][7200]['known'],416)
        self.assertEqual(b['seen'][7200]['full'],0)
