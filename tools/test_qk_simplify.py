"""Offline QK simplification tests. MIT, Jonathan Yantis."""
from itertools import product
import unittest

import qk_simplify as q
from qk_policy import pack_ids,unpack_ids


class Policy(unittest.TestCase):
    def test_four_shapes(self):
        table = q.shapes()
        self.assertEqual(len(set(map(id,table))),4)
        for phase,shape in enumerate(table):
            self.assertEqual(shape,q.sb.s.build(q.sb.s.PLANS['focused'],phase))
            self.assertEqual(q.shape_index(phase),q.shape_index(phase+18))

    def test_repeat_precedence(self):
        for topic in ('local','routed'):
            for sr,leased,marginal in product((False,True),repeat=3):
                delays = lambda cold: [q.repeat_delay(topic,sr,k,cold,marginal,leased)
                                       for k in (1,2,3)]
                self.assertEqual(delays(True),[3,6,None])
                self.assertEqual(delays(False),[0 if sr and leased else 1 if marginal else None,
                                                12 if marginal else None,None])
        self.assertEqual(q.repeat_delay('regional',False,2,False,False,False),12)
        self.assertIsNone(q.repeat_delay('regional',True,2,False,False,False))
        self.assertIsNone(q.repeat_delay('event',False,2,False,False,False))

    def test_recent_peers_and_expiry(self):
        h = {}
        def event(u,rx,t):
            return q.remember(h,u,rx,t,2)
        self.assertEqual(event(1,True,0),(False,False))
        self.assertEqual(event(2,False,1),(False,False))
        self.assertEqual(event(1,False,18),(True,False))
        self.assertEqual(event(3,True,19),(False,True))
        self.assertEqual(list(h),[1,3])
        self.assertEqual(event(1,True,37),(False,False))
        self.assertEqual(event(2,True,38),(False,False))
        self.assertEqual(len(h),2)

    def test_every_compact_demand(self):
        for role,per,maximum,base,budget in [('SR',12,19,103,152),('MR',3,3,99,111),('LR',3,2,99,111)]:
            for h in product(range(per+1),repeat=4):
                for n in range(maximum+1):
                    size,depth = q.grant_size(role,h,n)
                    self.assertIn(depth,(2,3,4))
                    self.assertEqual(size,base+n+sum(h[-depth:]))
                    self.assertLessEqual(size,budget)
                    if depth<4:
                        self.assertGreater(size+h[-depth-1],budget)
                    size,depth = q.grant_size(role,h,n,True)
                    self.assertGreaterEqual(depth,3 if role=='SR' else 4)
                    self.assertLessEqual(size,budget)
                    self.assertEqual(size,base+len(pack_ids(role,[0]*(n+sum(h[-depth:])))))
            with self.assertRaises(ValueError):
                q.grant_size(role,[0]*4,maximum+1)
            with self.assertRaises(ValueError):
                q.grant_size(role,[0,0,0,per+1],0)

    def test_packed_id_boundaries(self):
        for role in q.occ.ROLES:
            seats = q.b.PHY[role].seats
            for n in range(68):
                ids = [((j*17)^127)%seats for j in range(n)]
                self.assertEqual(unpack_ids(role,pack_ids(role,ids),n),ids)
            with self.assertRaises(ValueError):
                pack_ids(role,[seats])
            with self.assertRaises(ValueError):
                unpack_ids(role,b'\x80',1)
            with self.assertRaises(ValueError):
                unpack_ids(role,b'',1)
        self.assertEqual(pack_ids('SR',[127,1]),b'\xff\x00')

    def test_identical_baseline_and_audit(self):
        def fixture(variant):
            cls = q.GrantAudit if variant in ('ack','trim','packed') else q.Study
            s = q.conv.scenario('dense','double',1710,simulation=cls).select('resident',variant,6)
            s.first = q.occ.START//q.b.BEAT
            s.stop = s.first+54
            s.run().summary()
            return s
        base = fixture('reference')
        for name in ('table','eight','ack'):
            sim = fixture(name)
            self.assertEqual(sim.result(),base.result())
            self.assertEqual(sim.done,base.done)
            self.assertEqual(sim.meter,base.meter)
        capped = fixture('packed')
        for role,sites in capped.sites.items():
            rec = capped.audit_counts[role]
            self.assertGreater(rec['named'],0)
            self.assertEqual(rec['compact'],45*len(sites))
            self.assertTrue(all(capped.depth[i]>=2 for i in sites))
        self.assertLessEqual(max(map(len,capped.directions.values())),8)
        self.assertEqual(capped.stats['accepted'],capped.stats['confirmed']+capped.stats['pending_ack'])


if __name__=='__main__':
    unittest.main()
