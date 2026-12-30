"""Neighbor SF10 reception. Copyright (c) 2026 Jonathan Yantis. MIT."""
import unittest
from unittest.mock import patch

import loracell_neighbor as nr
from loracell_neighbor import Case, S, b, fb, lc, tr


def example(m):
    p=min((p for p in m.alarms if m.home[p.sender]==3),key=lambda p:p.born)
    return p,m.home[p.sender]


class Neighbors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with nr.packet_types():
            m=nr.build(Case('stagger','pair-early'),1710)
            m.stop=m.first+108
            with patch.object(lc.frame.packed,'grant_size',nr.pr.priority_grant):
                m.run().summary()
            lc.audit(m)
        cls.m=m

    def test_half_duplex(self):
        m=self.m
        for tick in range(18):
            events=lc.timetable(m.case,m.shapes,tick)
            for early,times in ((True,fb.TRAIN),(False,fb.STARTS)):
                overlay=[]
                for r in b.ROLES:
                    ordinary=fb.overlay(events,r,times[r],early,early)
                    guest=nr.stagger(events+ordinary,r,times[r])
                    self.assertEqual(len(guest),3)
                    self.assertTrue(all(t+width<=9700000 for _,_,t,_,width in guest))
                    overlay.extend(ordinary+guest)
                # Check both local and guest reservations as radio 0 work,
                # using the original per-radio access and transit validator.
                merged=events+[('A',r[1],t,n,w) for _,r,t,n,w in overlay]
                self.assertTrue(lc.check(m.case,sorted(merged,key=lambda e:e[2])))

    def test_paths_and_load(self):
        m=self.m
        self.assertEqual(len(m.partner),24)
        self.assertEqual((m.radio.margin,m.radio.rx,m.period),(0,0,6))
        for i,j in m.partner.items():
            self.assertEqual(m.partner[j],i)
            self.assertNotEqual(m.side[i],m.side[j])
            self.assertEqual(m.cells[i]['role'],m.cells[j]['role'])
        self.assertEqual(m.listen_stats['listens'],24*3*108)
        self.assertGreater(m.diag['pool_collisions'],0)
        self.assertTrue(m.remote and m.remote.keys()<=m.copied.keys()<=m.good_air)
        self.assertEqual(m.listen_stats['copies_sent'],len(m.copied))
        self.assertTrue(all(m.copied[p]<t<p.expires for p,t in m.remote.items()))
        self.assertTrue(all(p.born<m.ups[p]<=t<p.expires for p,t in m.alarm_done.items()))
        self.assertFalse(m.alarms.intersection(m.receipts))
        self.assertEqual(m.stats['samples'],6*len(m.enrolled))
        self.assertEqual(len(m.landed),m.stats['sensor_core'])
        self.assertEqual(len(tr.COST),nr.COPY)

    def test_never_skip_home_and_deduplicate(self):
        with nr.packet_types():
            m=nr.build(Case('stagger',loss=0),1710)
            p,home=example(m)
            router=m.router
            peer=m.partner[home]
            with patch.object(m,'hear_peer',return_value=True):
                for dt in (1,2,3):
                    m.listen_peer(p,home,p.born+dt*S,fb.SLOT)
            self.assertEqual(len(m.copied),1)
            path=[peer,router.parent[peer],router.parent[home],home]
            for j,(x,y) in enumerate(zip(path,path[1:])):
                self.assertNotIn(p,m.ups)
                self.assertNotIn(p,m.alarm_done)
                t=p.born+(4+j)*S
                packet=router.routes[x,y].next_packet(t,t,router.c)
                self.assertEqual(packet.size,52+80)
                self.assertEqual(len(packet.items),1)
                edge=next(e for e,ends in enumerate(router.edges) if set(ends)=={x,y})
                router.deliver(packet.items[0],router.edges[edge]==(x,y),edge,t)
            self.assertIn(p,m.first_via_peer)
            self.assertEqual(m.ups[p],t)
            m.route(p,home,(),t+S)
            self.assertEqual(m.ups[p],t)
            self.assertNotIn(p,m.alarm_done)
            self.assertEqual(router.routes[home,router.parent[home]].n,1)
            edge=router.edges.index((home,router.parent[home]))
            router.send(edge,0,True,t+2*S,400000,7)
            self.assertTrue(t<m.alarm_done[p]<p.expires)

    def test_retry_and_lost_copy(self):
        with nr.packet_types():
            m=nr.build(Case('retry',loss=100),1710)
            p,home=example(m)
            m.tick=p.born//b.BEAT
            with patch.object(m,'hear_peer',return_value=True):
                for dt in (1,2,3):
                    m.listen_peer(p,home,p.born+dt*S,fb.SLOT)
                self.assertNotIn(p,m.copied)
                m.tick+=1
                m.listen_peer(p,home,p.born+11*S,fb.SLOT)
            peer=m.partner[home]
            router=m.router
            edge=router.edges.index((peer,router.parent[peer]))
            for dt in (12,42):
                router.send(edge,0,True,p.born+dt*S,400000,7)
            self.assertEqual(router.c['erased'],2)
            self.assertEqual(router.c['retry'],1)
            router.forward(home,p.expires,nr.COPY,p.expires,(home,),nr.Copy(p,peer))
            self.assertNotIn(p,m.ups)
            self.assertNotIn(p,m.alarm_done)

    def test_study(self):
        runs=list(nr.study())
        self.assertEqual(len(runs),len(dict(runs)))
        self.assertTrue(all(0<n<=len(lc.SEEDS) for a,n in runs))
        with self.assertRaises(ValueError):
            Case('stagger','dual')
        with self.assertRaises(ValueError):
            Case('extra',rho=101)


if __name__=='__main__':
    unittest.main()
