"""Copyright (c) 2026 Jonathan Yantis. MIT. Offline fleet and offered demand checks."""
from collections import Counter
from unittest import TestCase
from unittest.mock import patch

import loracell_dynamic as d
from loracell_equal import Fleet, GRAPHS, LEVELS, t, lc, pipe, simulate


class FleetStudy(TestCase):
    def test_shared_and_dedicated_boards(self):
        with patch.dict(t.LOADS,LEVELS),patch.object(t,'Case',Fleet):
            for plan,count in (('single',24),('faster',36),('expanded',48)):
                for graph in GRAPHS:
                    run=pipe.Run('busy2' if plan=='single' else 'selective','event',plan,graph)
                    m=simulate(run,1710,beats=36)
                    self.assertEqual(len(m.air_by_board),count)
                    self.assertEqual(len(m.enrolled),416)
                    self.assertEqual(sum(m.air_by_board.values()),sum(m.stats[k+'_us']
                        for k in ('mgmt','grant','page','down','relay')))
                    seen=set()
                    for events,_ in m.variants.values():
                        self.assertTrue(t.check(run.case(),events))
                        sf9=Counter()
                        for k,r,at,_,width in events:
                            if k!='R' or r[0] not in (7,9):
                                continue
                            for edge,up,lo,hi,pos in r[1]:
                                seen.add(edge)
                                if plan=='single':
                                    self.assertEqual((lo,hi),(0,0))
                                if r[0]==9 and up:
                                    sf9[pos]+=1
                        self.assertEqual(len(sf9),1 if plan=='single' else 21)
                    self.assertEqual(seen,set(range(len(m.router.edges))))
                    if plan=='expanded':
                        self.assertGreater(sum(m.air_by_board[i,2] for i in m.hot),0)
                        self.assertEqual(m.combined_peak,max(sum(v for (j,_),v in m.air_by_board.items()
                                                                 if j==i) for i in t.PARENT))
                        self.assertEqual(m.board_peak,max(m.air_by_board.values()))
                        for i in m.hot:
                            self.assertEqual(len(m.side_users[i]),12)
                            self.assertTrue(m.side_users[i].issubset(m.talkers[i]))

    def test_ranked_load_and_matching_mesh(self):
        self.assertEqual((sum(d.DAY),sum(d.LAST)),(179179,12065))
        self.assertTrue(all(a>=b>0 for a,b in zip(d.DAY,d.LAST)))
        self.assertEqual(sorted(d.RANK),list(range(24)))
        self.assertAlmostEqual(23*sum(d.LAST)/sum(d.PRIOR),1.66,places=2)
        self.assertAlmostEqual(d.PEAK,1.65,places=2)
        def trace(m):
            return [(g[0].born,g[0].sender,g[0].targets,[m.replies[p][1] for p in g[:-1]])
                    for g in m.groups if d.START<=g[0].born<d.END]
        with patch.dict(t.LOADS,LEVELS),patch.object(lc.load,'demand',d.demand):
            peer=d.Airspace(d.mesh.Profile('us','event','ring'),1710,'open').m
            with patch.object(t,'Case',Fleet):
                m=simulate(pipe.Run('busy2','event','single','star'),1710,beats=1)
        sample=trace(m)
        self.assertEqual(sample,trace(peer))
        self.assertGreater(sum(at>=d.START+d.H for at,*_ in sample),.58*len(sample))
        self.assertGreater(sum(m.home[u]==4 for _,u,*_ in sample),.35*len(sample))
        self.assertEqual(len(set(at//(d.H//12) for at,*_ in sample)),24)
