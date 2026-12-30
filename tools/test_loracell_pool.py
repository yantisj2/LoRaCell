# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Shared access invariants, workload pairing, failures and reproducible totals."""
from collections import Counter
from io import StringIO
from unittest import TestCase

import loracell_pool_report as report
from loracell_pool_report import sim


class PoolTests(TestCase):
    def test_outage(self):
        start,end = sim.CUT//sim.B, sim.REPAIR//sim.B
        for n in (1,2,4):
            for mode in ('fixed','pool','rotate'):
                cfg = sim.Study(n,mode,2400*n,True)
                self.assertIsNone(sim.silent(cfg,start-1))
                self.assertIsNone(sim.silent(cfg,end))
                dark = [sim.silent(cfg,k) for k in range(start,end)]
                self.assertEqual(dark[:2],[0,0])
                self.assertEqual(set(dark),{0} if mode=='fixed' else set(range(0,2*n,2)))
                if mode!='fixed':
                    for phase in range(18):
                        self.assertEqual(set(dark[phase::18]),set(range(0,2*n,2)))
                    self.assertEqual(sum(Counter(dark).values()),90)

    def test_grants_and_carriers(self):
        for panel in report.PANELS:
            for st in sim.cases(panel):
                self.assertLessEqual(sim.site.certify(st.radios,1,6),32)
                size,depth = st.grant('SR',[18]*4,0,True)
                self.assertLessEqual(size,152)
                self.assertLess(depth,4)
                self.assertGreater(depth,0)
                self.assertEqual(st.config.clients%st.radios,0)
                self.assertLessEqual(st.config.clients,96)

    def test_catchup_is_disjoint(self):
        seats = list(range(128))
        for enrolled in (set(range(24)),set(range(96)),set(range(0,128,2))):
            slots = sim.retries(seats,enrolled)
            self.assertEqual(len(slots),len(set(slots.values())))
            self.assertGreater(len(slots),0)
            for (beat,pos),u in slots.items():
                self.assertIn(u,enrolled)
                self.assertIn(pos,range(7))
                self.assertNotIn(sim.b.ROWS[beat]*8+1+pos,enrolled)
                first = sorted(sim.b.ROWS)[u//8]
                self.assertIn((beat-first)%18,range(2,9))

    def test_replay_equal_with_one_radio(self):
        # The two policies collapse to the same grant and register on one board.
        one = sim.Study(1,'fixed',2400,True,catchup=True)
        shared = sim.replace(one,mode='pool')
        row = sim.run((shared,sim.SEEDS[0]))
        row['policy']='fixed'
        saved = next(r for r in report.read(report.SEEDS)
                     if int(r['seed'])==sim.SEEDS[0] and int(r['clients'])==24
                     and r['failure']==r['catchup']=='1')
        self.assertEqual({k:str(v) for k,v in row.items()},saved)

    def test_evidence(self):
        raw = list(report.read(report.SEEDS))
        rows = report.summarize(raw)
        self.assertEqual((len(raw),len(rows)),(528,48))
        out = StringIO()
        report.write(out,rows)
        self.assertEqual(out.getvalue(),report.SEEDS.with_name('loracell-pool.csv').read_text())

    def test_mismatched_seed_rejected(self):
        raw = list(report.read(report.SEEDS))
        raw[0]['trace']='edited'
        with self.assertRaises(AssertionError):
            report.summarize(raw)
