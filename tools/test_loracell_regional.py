"""Copyright (c) 2026 Jonathan Yantis. MIT. Regional routing and overload tests."""
from collections import Counter
from unittest.mock import patch
import unittest

import loracell_overload as stress
import loracell_regional as region
from loracell_regional import valley, t, sr


class RegionalTest(unittest.TestCase):
    def test_assigned_access_and_backhaul(self):
        with valley.fixture('uneven','bypass') as graph, patch.object(t,'Case',region.Deployment):
            for mode in ('two','four','four-feeders','four-fast','six','six-fast'):
                m = region.simulate(mode,graph,1710,beats=36)
                config = region.BUILDS[mode]
                self.assertGreaterEqual(len(m.merged),18)
                self.assertEqual(len(m.air_by_board),42+2*len(config.towns))
                self.assertEqual(len(m.eligible_sr),24*len(config.towns))
                self.assertEqual(m.hot,config.towns)
                self.assertGreater(m.costs['repeat_us'],0)
                for i in m.hot:
                    self.assertEqual([len(g) for g in m.owners[i]],[8]*3)
                    self.assertEqual(set().union(*m.owners[i]),set(m.talkers[i]))
                for events in m.merged.values():
                    town = [(kind,role,at,n,w) for k,r,at,_,w in events if k=='R' and r[0]=='town'
                            for _,kind,role,n in [r]]
                    roles = Counter(r[0] for k,r,*_ in town if k=='R')
                    self.assertEqual(roles['access'],9)
                    self.assertEqual(roles['return'],2)
                    self.assertEqual(roles['local-d'],9)
                    self.assertTrue(all(a+n*w<=b for (_,_,a,n,w),(_,_,b,_,_) in zip(town,town[1:])))
                    self.assertTrue(all(at+n*w<=region.B for _,_,at,n,w in town))
                    links = Counter()
                    for k,r,at,_,w in events:
                        if k=='R' and r[0] in (7,9):
                            self.assertLessEqual(w-sr.GUARD,400000)
                            for e,up,lo,hi,_ in r[1]:
                                x,y = m.router.edges[e]
                                if x in m.hot:
                                    self.assertEqual((lo,hi),(1,1))
                                if r[0]==9 and up:
                                    links[x,y]+=1
                    for i in m.hot:
                        self.assertEqual(links[i,i-6],9 if config.rapid_feeders else 3)
                    for a,b in sum(valley.PASSES['bypass'],()):
                        self.assertEqual(links[a,b],4 if config.rapid_core else 2)

    def test_workloads_scale_only_private_traffic(self):
        with patch.dict(t.LOADS,stress.DEMAND):
            for case in stress.scenarios(stress.DEMAND,stress.GRAPHS):
                a = case.case()
                self.assertEqual([a.clients_at(i) for i in (0,4,8)],[48,24,8])
                self.assertEqual(a.boards if case.mode=='busy2' else 24,36 if case.mode=='busy2' else 24)
                self.assertEqual(a.target,sum(a.demand(i)[0] for i in range(24)))
                for i in range(24):
                    rate,share = a.demand(i)
                    old,old_share = t.Case(a.graph,a.plan,'event').demand(i)
                    self.assertEqual(share,old_share)
                    self.assertEqual(rate*5568,old*a.target)
                    self.assertEqual(rate*4%6,0)
