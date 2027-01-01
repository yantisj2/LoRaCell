# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Check the proposal's denominators and decisions against the saved trials."""
import csv
from pathlib import Path
import unittest


def tables(name):
    path = Path(__file__).resolve().parents[1] / 'docs/five-second/data' / name
    with path.open(newline='') as f:
        return list(csv.DictReader(f))


class PilotData(unittest.TestCase):
    def test_fixed(self):
        rows = tables('service/trials.csv')
        self.assertEqual(len(rows), 569)
        key = lambda r: (r['load'], r['graph'], r['seed'])
        baseline = {key(r): r for r in rows if r['mode'] == 'priority'}
        shared = [r for r in rows if r['mode'] == 'sparePlusAuto']
        self.assertEqual(len(shared), 80)
        self.assertEqual(set(map(key, shared)), set(baseline))
        for r in shared:
            for field in ('trace', 'samples_trace', 'priority_trace', 'groups_trace',
                          'all_planned', 'proof60', 'all_verified', 'alarm180', 'fresh', 'regional60'):
                self.assertEqual(r[field], baseline[key(r)][field])
        self.assertEqual(sum(int(r['all_runs']) for r in shared), 79)
        self.assertEqual(sum(int(r['joint_runs']) for r in shared), 70)

    def test_mobile(self):
        trials = tables('mobile/trials.csv')
        self.assertEqual(len(trials), 180)
        direct = [r for r in trials if r['stage'] == 'runs' and r['mode'] == 'direct']
        for count in (2, 3):
            rows = [r for r in direct if int(r['radios']) == count]
            self.assertEqual(len(rows), 16)
            self.assertEqual(sum(int(r['pass_all']) for r in rows), 16)
            self.assertEqual(sum(int(r['budget_pass']) for r in rows), 16 if count == 2 else 8)
            self.assertEqual(sum(int(r['dm_n']) for r in rows), 13056)
            self.assertEqual(sum(int(r['dm_ack']) for r in rows), 13055 if count == 2 else 13056)
        self.assertFalse(any(int(r['pass_all']) for r in trials if r['mode'] != 'direct'))

    def test_field(self):
        rows = tables('commissioning/field.csv')
        self.assertEqual(len(rows), 1024)
        for radios in (2, 3):
            for case in ('normal','fade','one-way','no-report'):
                group = [r for r in rows if int(r['radios']) == radios and r['case'] == case]
                self.assertEqual({int(r['seed']) for r in group}, set(range(61305, 61433)))
                for r in group:
                    allowed = case in ('normal', 'fade')
                    self.assertEqual(r['ready_for_simulation'], str(allowed))
                    self.assertEqual(r['hold'], str(case == 'no-report'))
                    self.assertEqual(int(r['review_radios']), 3 * radios if allowed else 0)
