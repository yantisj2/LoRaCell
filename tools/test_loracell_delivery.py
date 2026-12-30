# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Offline checks for the selective tower and delivery experiments."""
from collections import Counter
from unittest import TestCase
from unittest.mock import patch

import loracell_delivery as study
from loracell_delivery import t, lc, shared, d, LEVELS


class Delivery(TestCase):
    def test_compiled_windows(self):
        with patch.dict(t.LOADS, LEVELS), patch.object(lc.load, 'demand', d.demand):
            for plan, graph, boards in (('settle','star',24),('rangefast','ring',24),
                                        ('bridge','line',25),('heal2','star',26),
                                        ('range3','line',27),('range4','ring',28)):
                with self.subTest(plan=plan):
                    m = shared.run_model(plan,graph,'plus',1710,beats=24)
                    self.assertEqual(len(m.air_by_board),boards)
                    self.assertEqual(len(m.enrolled),416)
                    edges = set()
                    for events,_ in m.compiled.values():
                        tags = Counter()
                        for kind, role, at, n, width in events:
                            if kind!='R':
                                continue
                            if role[0] in (7,9):
                                for edge,up,*_ in role[1]:
                                    edges.add((edge,up))
                            elif role[0]=='town':
                                tags[role[2][0]]+=1
                            elif role[:2]==('local-d','MR') and width==t.tr.rf(10,64)+30000:
                                tags['robust']+=1
                        self.assertEqual(tags['access'],6)
                        self.assertEqual(tags['robust'],shared.PLANS[plan].robust)
                    self.assertEqual(edges,{(e,v) for e in range(len(m.router.edges)) for v in (True,False)})

    def test_town_board_sharing(self):
        with patch.dict(t.LOADS, LEVELS), patch.object(lc.load, 'demand', d.demand):
            for plan,n in (('pair3',31),('pair4',32),('wide1',37)):
                m = study.study.run_model(plan,'ring','plus',1710,beats=24)
                self.assertEqual(len(m.air_by_board),n)
                self.assertGreater(m.air_by_board[4,m.side_board],0)
                self.assertEqual(m.board_peak,max(m.air_by_board.values()))

    def test_deadline_denominators(self):
        # One full paired comparison exercises missed conversations, first
        # reception, duplicate suppression and the hour after scoring ends.
        trials = [study.job((p,'star','eighth',1710,None)) for p in ('us','rangefast')]
        self.assertEqual(trials[0]['trace'],trials[1]['trace'])
        for row in trials:
            c = row['counts']
            self.assertEqual(c['posts']*103,c['regional_wanted'])
            self.assertEqual(c['proof3600'],c['all_verified'])
            for prefix in study.SPLITS:
                sequence = [c[prefix+str(s)] for s in study.LIMITS]
                self.assertEqual(sequence,sorted(sequence))
            for s in map(str,study.LIMITS):
                self.assertLessEqual(c['proof'+s],c['dm'+s])
                self.assertLessEqual(103*c['everyone'+s],c['listeners'+s])
