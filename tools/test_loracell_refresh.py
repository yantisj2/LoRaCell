# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Reject stale or unmatched trials before generating comparisons."""
import csv
import importlib.util
import io
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location('service',ROOT/'sites/loracell/service.py')
site=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(site)


class MatchedResults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw=(ROOT/'docs/loracell-refresh/loracell-service-seeds.csv').read_bytes()
        cls.rows=list(csv.DictReader(io.StringIO(cls.raw.decode())))

    def test_ideal_sensing_checks_every_shared_receiver(self):
        from types import SimpleNamespace
        from loracell_receiver import Airspace
        sim=Airspace.__new__(Airspace)
        sim.a=SimpleNamespace(ideal=True)
        sim.reach='open'
        sim.busy=[10,25,40]
        sim.backup={}
        self.assertEqual(sim.sensed(0,0,(0,2)),40)

    def test_board_budget(self):
        from collections import Counter, deque
        from loracell_service import Wide
        sim=Wide.__new__(Wide)
        self.assertTrue(sim.meter_boards)
        sim.windows=deque()
        sim.window_totals=Counter()
        sim.board_peak=sim.combined_peak=0
        sim.previous=Counter()
        # At 3 s per beat each board uses 1,080 s across the hour.
        for _ in range(360):
            sim.air_by_board=sim.previous+Counter({(0,0):3_000_000,(0,1):3_000_000})
            sim.finish_beat()
        self.assertEqual(sim.board_peak,1_080_000_000)
        self.assertEqual(sim.combined_peak,2_160_000_000)
        # Exceed a single physical board. The check must still trip.
        with self.assertRaises(AssertionError):
            for _ in range(180):
                sim.air_by_board=sim.previous+Counter({(0,0):7_000_000})
                sim.finish_beat()

    def test_shared_workload(self):
        self.assertEqual(len(self.rows),2352)
        groups=site.aggregate(self.raw)
        self.assertEqual(4*len(groups),len(self.rows))
        for plan in site.PLANS:
            traces=[r for r in groups if r['plan']==plan and r['policy']=='service']
            self.assertEqual(len(traces),72)
            self.assertEqual(len({r['hours'] for r in traces}),1)

    def reject(self,**fields):
        line=self.rows[0].copy()
        line.update(fields)
        buf=io.StringIO()
        w=csv.DictWriter(buf,list(line))
        w.writeheader()
        w.writerow(line)
        w.writerows(self.rows[1:])
        with self.assertRaises(ValueError):
            site.aggregate(buf.getvalue().encode())

    def test_workload_swap(self):
        self.reject(trace='0'*64)

    def test_duplicate_seed(self):
        self.reject(seeds=self.rows[1]['seeds'])

    def test_missing_trial(self):
        with self.assertRaises(ValueError):
            site.aggregate(self.raw.rsplit(b'\n',2)[0])

    def test_receipt_without_delivery(self):
        self.reject(proof10=int(self.rows[0]['dm10'])+1)

    def test_duplicate_listener(self):
        self.reject(listeners3600=int(self.rows[0]['regional_wanted'])+1)

    def test_wrong_population(self):
        self.reject(clients=352)

    def test_pass_threshold(self):
        self.reject(passed=1-int(self.rows[0]['passed']))

    def test_paired_restart(self):
        buckets={}
        with (ROOT/'docs/loracell-stagger/runs.csv').open() as f:
            for row in csv.DictReader(f):
                key=(row['panel'],row['seed'])
                sig=tuple(row[k] for k in ('pending_n','resident_trace','full_trace','opened_n','cut_alarms'))
                self.assertEqual(buckets.setdefault(key,sig),sig)
                self.assertLessEqual(int(row['pending_180']),int(row['pending_ok']))
                self.assertLessEqual(int(row['pending_ok']),int(row['pending_n']))
        self.assertEqual(32,len(buckets))


if __name__=='__main__':
    unittest.main()
