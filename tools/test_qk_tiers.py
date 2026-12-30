"""Two-tier region tests. Copyright (c) 2026 Jonathan Yantis. MIT."""
from collections import Counter
import unittest
import loracell_tiers as t


class TwoTier(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        a=t.Case('ring','one','solo')
        with t.model(a):
            m=t.build(a,1710)
            m.stop=m.first+108
            m.run().summary()
            t.lc.audit(m)
        cls.m=m

    def test_end_to_end(self):
        m=self.m
        self.assertEqual(m.router.cost,33)
        self.assertEqual(m.period,6)
        self.assertEqual(m.test.upgraded,(4,))
        self.assertEqual(m.stats['samples'],6*416)
        self.assertEqual(len(m.landed),m.stats['sensor_core'])
        self.assertTrue(m.router.busy['core'] and m.router.busy['shared'] and m.router.busy['extra'])
        self.assertTrue(m.alarm_done and m.receipts)
        self.assertFalse(m.alarms.intersection(m.receipts))
        self.assertTrue(all(p.born<m.ups[p]<=x<p.expires for p,x in m.alarm_done.items()))
        self.assertTrue(all(i in p.arrived and p.born<=x<p.expires for (p,i),x in m.router.ready.items()))
        self.assertTrue(any(q.heard=={p.sender} for p,q in m.receipts.items()))

    def test_calendars(self):
        # All 18 beat shapes and 5 positions of the rotating feeder.
        for plan in t.PLANS:
            a=t.Case(plan=plan)
            row=Counter()
            for tick in range(90):
                e=t.schedule(a,self.m.shapes,tick)
                extras=[]
                for r in t.b.ROLES:
                    appointments=t.fb.overlay(e,r,t.fb.TRAIN[r],True,True)
                    extras.extend(appointments+t.nr.stagger(e+appointments,r,t.fb.TRAIN[r]))
                self.assertTrue(t.check(a,sorted(e+extras,key=lambda it:it[2])))
                positions=set()
                for kind,role,_,_,_ in e:
                    if kind!='R' or type(role[0])!=int:
                        continue
                    for edge,up,lo,hi,pos in role[1]:
                        x,y=t.links(a)[edge]
                        if x>=4:
                            self.assertFalse(lo and x not in a.upgraded)
                            if up:
                                row[x]+=1
                        tx=x if up else y
                        self.assertNotIn((tx,pos),positions)
                        positions.add((tx,pos))
            self.assertTrue(all(row[i] for i in t.ORDER))
            if plan=='reserved':
                self.assertEqual((row[4],row[8]),(180,45))
            if plan=='one':
                self.assertEqual(row[4]-row[5],180)

    def test_backbone(self):
        for graph in t.ROUNDS:
            a=t.Case(graph,cut=True)
            for failed in (False,True):
                paths=t.next_hop(a,failed)
                self.assertEqual(len(paths)==24*23,not failed or graph in ('ring','mesh'))
                for src,dst in paths:
                    visited=set()
                    while src!=dst:
                        self.assertNotIn(src,visited)
                        visited.add(src)
                        hop=paths[src,dst]
                        if failed:
                            self.assertNotEqual({src,hop},{0,1})
                        self.assertTrue(hop==dst or hop in t.HUBS)
                        src=hop
            self.assertEqual(t.erasure(a,0,1,9,t.CUT//t.B),100)
            self.assertEqual(t.erasure(a,0,1,9,t.RESTORE//t.B),3)

    def test_placement_and_preserved_work(self):
        a=t.Case()
        self.assertEqual(t.placement(a,20),5)
        self.assertEqual(t.placement(a,0),0)
        self.assertEqual(sum(t.erasure(a,20,0,7,k)==100 for k in range(180)),6)
        equal=t.Case(rf='equal')
        self.assertTrue(all(t.erasure(equal,20,0,7,k)==t.erasure(equal,20,0,9,k) for k in range(180)))
        before=self.m
        other=t.Case('star','split','solo',True)
        with t.model(other):
            m=t.build(other,1710)
        self.assertEqual(len(m.groups)*6,4*other.target)
        self.assertEqual(m.enrolled,before.enrolled)
        self.assertEqual(m.authorized,before.authorized)
        self.assertEqual(m.radio.power,before.radio.power)
        self.assertEqual([(g[0].born,g[0].sender,g[0].targets) for g in m.groups],
                         [(g[0].born,g[0].sender,g[0].targets) for g in before.groups])
        self.assertEqual(m.net.members,before.net.members)

    def test_catalog(self):
        panel=list(t.study())
        self.assertEqual(len(panel),len(dict(panel)))
        self.assertTrue(all(0<n<=len(t.lc.SEEDS) for a,n in panel))
        for a,_ in panel:
            self.assertEqual(len(t.links(a)),20+sum(len(s) for s in t.ROUNDS[a.graph]))
            self.assertEqual(a.boards,20+4*(a.lanes+1)+len(a.upgraded))


if __name__=='__main__':
    unittest.main()
