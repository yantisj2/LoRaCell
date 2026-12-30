"""Offline end-to-end and parallel model tests. Copyright (c) 2026 Jonathan Yantis. MIT."""
from collections import Counter
from unittest.mock import patch
import unittest

import loracell_pipeline as p
from loracell_pipeline import mesh, t, b, lc, S, B, H


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        a=p.Run('third')
        with t.model(a.case()),patch.object(lc,'timetable',lambda _,shapes,tick:p.schedule(a,shapes,tick)):
            m=p.build(a,1710)
            m.stop=m.first+108
            cls.expected=set(mesh.samples(m))
            m.run().summary()
            lc.audit(m)
        cls.m=m

    def test_same_beat_complete_and_real_receipts(self):
        m=self.m
        self.assertEqual(self.expected,m.issued)
        self.assertEqual(len(m.issued),len(m.enrolled)*6)
        self.assertTrue(m.observed['extra_attempts'])
        self.assertEqual(m.router.c['bus_deadline'],0)
        self.assertGreater(m.router.c['bus_tries'],m.router.c['bus_requests'])
        self.assertTrue(m.router.busy['core'] and m.router.busy['extra'])
        self.assertFalse(set(m.receipts)&m.alarms)
        self.assertTrue(any(q.heard=={x.sender} for x,q in m.receipts.items()))
        complete=0
        for group in m.groups:
            for x in group:
                if x not in m.generated or x.serial not in m.done:
                    continue
                end=m.done[x.serial]
                i,j=m.home[x.sender],next(iter(x.targets))
                self.assertTrue(x.born<m.ups[x]<=x.at_cell<end)
                if i>=4 and j>=4 and i%4!=j%4 and x.born//B==end//B:
                    complete+=1
        self.assertGreater(complete,0)

    def test_conflicts_and_preserved_positions(self):
        cases=list(p.study())
        for a in cases:
            if not isinstance(a,p.Run):
                continue
            case=a.case()
            for tick in range(90):
                ref=t.schedule(case,self.m.shapes,tick)
                e=p.schedule(a,self.m.shapes,tick)
                def protected(events):
                    return [x for x in events if x[0] in ('S','P','W') or
                            (x[0]=='R' and x[1][0]=='return')]
                self.assertEqual(protected(e),protected(ref))
                if a.mode=='base':
                    self.assertEqual(e,ref)
                used=set()
                for k,r,at,n,w in e:
                    if k=='R' and isinstance(r[0],int):
                        for idx,up,lo,hi,pos in r[1]:
                            site=t.links(case)[idx][int(not up)]
                            self.assertNotIn((site,pos),used)
                            used.add((site,pos))
                    if k=='R' and r[0]=='fast':
                        self.assertEqual(w,3*(t.tr.rf(8,72)+30000))
                for role in b.ROLES:
                    train=t.fb.TRAIN[role]
                    extras=t.fb.overlay(e,role,train,True,True)
                    e+=extras+t.nr.stagger(e+extras,role,train)
                self.assertTrue(t.check(case,sorted(e,key=lambda x:x[2])))

    def test_bus_deadlines_in_start_order(self):
        a=p.Run()
        with t.model(a.case()):
            r=p.Router(self.m)
            r.floor=0
            r.bus_rng.random=lambda:1
            self.assertEqual(r.local(300000,400000,1,3),303000)
            self.assertEqual(r.local(10000,50000,2,3),13000)
            self.assertEqual(r.local(10000,50000,1,3),16000)
            self.assertEqual(r.local(299000,400000,1,3),306000)
            self.assertIsNone(r.local(299000,306000,1,3))
            self.assertEqual(r.local(299000,306000,1,2),302000)

    def test_populations_and_direct_paths(self):
        peer=mesh.Mesh(mesh.Profile('us','event'),1710)
        self.assertEqual(peer.m.talkers,self.m.talkers)
        self.assertEqual(peer.m.radio.power,self.m.radio.power)
        self.assertEqual(peer.m.net.members,self.m.net.members)
        self.assertEqual({(p.born,p.sender) for p in peer.m.alarms},
                         {(p.born,p.sender) for p in self.m.alarms})
        self.assertEqual([(g[0].born,g[0].sender,g[0].targets) for g in peer.m.groups],
                         [(g[0].born,g[0].sender,g[0].targets) for g in self.m.groups])
        self.assertEqual(peer.hops,5)
        self.assertEqual(mesh.route(peer.case,4,6),(4,0,1,2,6))
        self.assertEqual(len(list(mesh.samples(peer.m))),80*len(peer.m.enrolled))

    def test_termination_and_matching(self):
        # Use two networks and the identical traffic fixture. The ideal
        # sensitivity has no hidden-terminal collisions.
        rows=[]
        for mode,ideal in [('mediumfast',False),('us',True)]:
            a=mesh.Profile(mode,'field',ideal=ideal)
            r=p.job((a,1710,None))
            c=r['c']
            self.assertEqual(c['collisions']==0,ideal)
            self.assertGreater(c['ack_tx'],0)
            self.assertGreater(c['all_delivered'],c['all_verified'])
            self.assertGreater(c['lag_remote_proof'],0)
            self.assertLessEqual(c['lag_remote_same'],c['lag_remote_ten'])
            self.assertLess(c['all_delivered'],c['all_planned'])
            rows.append((a,r))
        self.assertEqual(len(p.summarize([a for a,_ in rows],iter(r for _,r in rows),[1710])),2)

    def test_sensor_does_not_request_receipt(self):
        a=mesh.Profile('longfast','field')
        m=mesh.Mesh(a,1710)
        m.events.clear()
        m.hear=lambda *_:False
        u=m.m.talkers[0][0]
        m.reading((u,m.now))
        m.run()
        self.assertEqual(m.c['tx_frames'],1)
        self.assertEqual(m.c['ack_tx'],0)
        self.assertEqual(m.c['landed'],0)

    def test_airtime_and_unreached_quantile(self):
        self.assertEqual(mesh.air('us',44),184832)
        self.assertEqual(mesh.air('longfast',48),600064)
        self.assertEqual(mesh.air('mediumfast',48),170496)
        self.assertEqual(mesh.size('us','ack',2),10)
        c=Counter(n=5,ok=3,s1=2,s8=1)
        self.assertIsNone(p.quantile(c,'',90))
        self.assertEqual(p.quantile(c,'',50),8)


if __name__=='__main__':
    unittest.main()
