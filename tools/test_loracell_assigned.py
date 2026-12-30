"""Copyright (c) 2026 Jonathan Yantis. MIT. Offline 24-site receiver and schedule checks."""
from collections import Counter
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import loracell_reliability as r
from loracell_receiver import Airspace, mesh
from loracell_assigned import AssignedCase, LEVELS, lc, t, pipe, simulate
from loracell_regional import sr


class RadioStudy(TestCase):
    def test_three_opportunities(self):
        with patch.dict(t.LOADS,LEVELS):
            m=simulate(pipe.Run('triple','plus','town','star'),1710,beats=36)
        self.assertEqual(len(m.hot),4)
        self.assertEqual(len(m.air_by_board),36)
        self.assertTrue(m.costs['repeat_us'])
        for i in m.hot:
            self.assertEqual([len(row) for row in m.owners[i]],[8,8,8])
            self.assertEqual(set().union(*m.owners[i]),set(m.talkers[i]))
        for events in m.merged.values():
            busy=[(e[1],e[2],at,e[3],w) for k,e,at,n,w in events if k=='R' and e[0]=='town']
            count=Counter(role[0] for kind,role,*_ in busy if kind=='R')
            self.assertEqual((count['access'],count['local-d'],count['return']),(9,9,2))
            self.assertTrue(all(x[2]+x[3]*x[4]<=y[2] for x,y in zip(busy,busy[1:])))
            self.assertLessEqual(busy[-1][2]+busy[-1][3]*busy[-1][4],9700000)
            for k,e,_,_,w in events:
                if k=='R' and e[0] in (7,9):
                    self.assertLessEqual(w-sr.GUARD,400000)
                    for edge,_,lo,hi,_ in e[1]:
                        if m.router.edges[edge][0] in m.hot:
                            self.assertEqual((e[0],lo,hi),(9,1,1))
        case=AssignedCase('ring','town','event')
        self.assertEqual(sorted(e for j in (0,1) for e,_ in case.feeders(0,j)),list(range(4,20)))

    def test_selective_applies_only_to_awake_routine_messages(self):
        m=r.Selective.__new__(r.Selective)
        m.hot=(4,)
        m.policy='selective'
        m.radio=SimpleNamespace(estimate=[6])
        m.originals={}
        m.urgent_posts=set()
        m.alarms=set()
        p=t.b.Post(1,1,'local',{4:(0,)},0,100)
        d=t.b.Delivery(p,4)
        d.copies=1
        d.cold=False
        with patch.object(r.a.Regional,'extra_copy',return_value=True):
            self.assertFalse(m.extra_copy(d))
            m.radio.estimate[0]=5.99
            self.assertTrue(m.extra_copy(d))
            m.radio.estimate[0]=10
            d.cold=True
            self.assertTrue(m.extra_copy(d))
            d.cold=False
            m.urgent_posts.add(p)
            self.assertTrue(m.extra_copy(d))
            m.urgent_posts.clear()
            m.originals[p]=object()
            self.assertTrue(m.extra_copy(d))

    def test_client_conflict_marks_both_transmissions(self):
        m=Airspace(mesh.Profile('us','event','star'),1710,'open')
        x,y,z=[u+mesh.CLIENT for u in m.m.talkers[0][:3]]
        one,two=set(),set()
        m.on_air(x,(0,),m.now+100000,one)
        m.now+=100
        m.on_air(y,(0,),m.now+200000,two)
        self.assertFalse(m.hear(x,z,one))
        self.assertFalse(m.hear(y,z,two))
        self.assertFalse(m.hear(y,x,two))
        self.assertEqual(m.c['client_conflicts'],3)
        self.assertEqual(m.frame_airtime(SimpleNamespace(kind='ack'),3),mesh.air('us',14))
        m.client_groups[x]=1
        self.assertFalse(m.audible(x,z))
        self.assertTrue(m.audible(y,z))
        self.assertFalse(m.direct(x-mesh.CLIENT,z-mesh.CLIENT))

    def test_fallback_neighbors_keep_working(self):
        m=Airspace(mesh.Profile('mediumfast','event','star'),1710,'open')
        dst=m.m.talkers[0][0]+mesh.CLIENT
        pkt=mesh.Packet('data',object(),(0,),m.now+mesh.H,seen={0},goal=dst)
        with patch.object(m,'hear',return_value=True), patch.object(m,'arrived') as receive, \
             patch.object(m,'queue') as send:
            m.flood(pkt,set())
        receive.assert_called_once()
        self.assertEqual({call.args[0].path[-1] for call in send.call_args_list},set(m.near[0][1:]))
