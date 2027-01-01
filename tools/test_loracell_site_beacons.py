# Copyright (c) 2026 Jonathan Yantis. MIT.
from random import Random
from dataclasses import replace
import unittest

import loracell_config as config
import loracell_site_beacons as study


class PublicDiscovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.plans = config.book()

    def ridge(self, name):
        return [b for b in self.plans[name] if b.site == 1]

    def test_site_snapshot(self):
        boards = self.ridge('maximum')
        wire = study.beacon(boards, 257)
        self.assertEqual(len(boards), 8)
        self.assertEqual(len(wire), 18)
        self.assertEqual(wire, study.beacon(boards[::-1], 257))
        self.assertEqual(study.hint(wire),
                         ((5, 34, 1), 101, 1, {1: 1, 3: 3, 5: 5, 7: 7}, 15))
        self.assertEqual(study.hint(study.beacon(self.ridge('peered'), 0))[-1], 5)
        self.assertEqual(study.beacon(self.ridge('gateways'), 0),
                         study.beacon(self.ridge('dedicated'), 0))

    def test_scope_and_validation(self):
        with self.assertRaises(ValueError):
            study.beacon(self.plans['maximum'], 0)
        with self.assertRaises(ValueError):
            study.beacon(config.preset_nodes('ring24')[:1], 0)
        wire = study.beacon(self.ridge('solo'), 0)
        for bad in (wire[:-1], b'\0' + wire[1:], wire[:-1] + b'\xff'):
            with self.assertRaises(ValueError):
                study.hint(bad)

    def test_admission(self):
        default = study.beacon(self.ridge('solo'), 0)
        self.assertEqual(study.decode(default)[-1], study.Admission())
        policy = study.Admission('open', temporary=True)
        with self.assertRaises(ValueError):
            study.beacon(self.ridge('solo'), 0, policy=policy)
        node, = self.ridge('solo')
        node = replace(node,args=dict(node.args,enrollment=['open']))
        wire = study.beacon([node], 0, policy=policy)
        site, _, _, cells, _, public = study.decode(wire)
        self.assertEqual(len(wire),18)
        self.assertEqual(policy,public)
        position,cell = next(iter(cells.items()))
        page = study.JoinWindow(site,position,cell,100,policy,True,True,16)
        for kind in ('claim','invite','temporary'):
            self.assertEqual(study.request(wire,kind,page,100,.01),48)
            self.assertEqual(study.request(wire,kind,page,100,.1),0)
        for change in (dict(site=(0,0,0)),dict(beat=99),dict(position=0),dict(cell=256),
                       dict(verified=False),dict(clock_valid=False),dict(divisor=0),
                       dict(policy=study.Admission('closed')),dict(policy=study.Admission()),
                       dict(policy=study.Admission('open',paused=True))):
            self.assertFalse(study.request(wire,'claim',replace(page,**change),100,.01))
        self.assertFalse(study.request(wire,'claim',None,100,.01))
        self.assertFalse(study.request(default,'claim',page,100,.01))
        self.assertFalse(study.request(default,'temporary',page,100,.01))
        self.assertFalse(study.request(wire,'temporary',replace(page,policy=study.Admission('open')),100,.01))
        legacy = bytearray(default)
        legacy[0] = study.LEGACY
        self.assertRaises(ValueError,study.decode,legacy)
        legacy[9] &= 15
        self.assertIsNone(study.decode(legacy)[-1])
        self.assertFalse(study.request(legacy,'claim',None,100,.01))
        for bad in (0x30,0x40,0xf0):
            self.assertRaises(ValueError,study.decode,wire[:9]+bytes([bad])+wire[10:])
        link = next(n for n in self.ridge('dedicated') if 'access' not in n.args and n.links)
        self.assertEqual(study.decode(study.beacon([link],0,policy=policy))[-1],study.Admission('closed'))

    def test_window(self):
        self.assertEqual(study.AIR, 27776)
        self.assertLessEqual(study.LAUNCH + study.ERROR + study.AIR + study.SWITCH,
                             study.CLOSE)
        self.assertIsNone(study.tuned(29_999, False, 0))
        self.assertEqual(study.tuned(30_000, False, 0), 0)
        self.assertIsNone(study.tuned(59_990_000, True, 20))
        self.assertEqual(study.tuned(60_040_000, True, -20), 1)

    def test_sparse_windows(self):
        for stride in (4, 6, 10):
            observed = []
            for seed in range(20):
                start = Random(seed).randrange(3600 * study.SECOND)
                any_site, target, neighbors = study.trial(seed, 4, 4, stride=stride)
                for t in [any_site, target, *neighbors]:
                    if t is not None:
                        observed.append(t)
                        beat = start + t - study.LAUNCH - study.AIR
                        self.assertEqual(beat % (stride * study.BEAT), 0)
            self.assertTrue(observed)

    def test_sparse_counts_and_costs(self):
        sparse = list(study.rows(16, sparse=True))
        self.assertEqual(len(sparse), 48)
        for r in sparse:
            self.assertEqual(r['n'], 16 * (r['sites'] - 1 if r['metric'] == 'neighbor' else 1))
            self.assertAlmostEqual(r['reserved_s_h'] * r['stride_beats'], 36)
            self.assertAlmostEqual(r['tx_s_h'] * r['stride_beats'] * r['period'], 9.99936)
            deadlines = [r[k] for k in ('by60', 'by300', 'by900', 'by1800', 'n')]
            self.assertEqual(deadlines, sorted(deadlines))

    def test_collision_blackout_and_deadlines(self):
        # Transmitting every beat never lets two sites hear each other.
        miss = (None, None, [None])
        self.assertEqual(study.trial(1, 2, 1), miss)
        self.assertEqual(study.trial(1, 2, 4, blocked=True), miss)
        self.assertIsNotNone(study.trial(1, 2, 4, True, True)[0])
        counts = study.score([60 * study.SECOND, 301 * study.SECOND, None])
        self.assertEqual((counts['by60'], counts['by300'], counts['by1800']), (1, 1, 2))
        self.assertEqual(counts['p95_s'], '>1800')


if __name__ == '__main__':
    unittest.main()
