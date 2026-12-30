"""Offline QK pool invariants. Copyright (c) 2026 Jonathan Yantis. MIT."""
import unittest
from collections import Counter

import numpy as np

import qk_cell as q
import qk_delivery as d
import qk_shared as s


class Pool(unittest.TestCase):
    def test_costs(self):
        self.assertEqual(s.budget('base', 'private')['fallback_ms']*16, 76480)
        self.assertEqual(s.budget('base', 'pairs')['fallback_ms']*16, 20480)
        self.assertEqual(s.budget('base', 'device')['fallback_ms']*16, 40960)
        wide = s.budget('wide', 'surge')
        self.assertEqual((wide['lanes'], wide['bytes'], wide['page_bytes']), (832, 75264, 200))
        self.assertEqual((wide['worst_row_ms'], wide['cell_charged_us']), (6860, 8800848))
        self.assertEqual(wide['carrier_charged_us'], s.QK_COST)
        with self.assertRaises(ValueError):
            list(s.rescue_schedule('four', 0, True))

    def test_assignment(self):
        for plan, counts in s.PLANS.items():
            owner, phy, order = s.population(plan)
            self.assertEqual(len(owner), sum(counts)*16)
            self.assertEqual(set(owner), set(range(256)))
            self.assertEqual(len(set(zip(owner, order))), len(owner))
            self.assertEqual(len(set(zip(owner, phy))), 256)
            self.assertLessEqual(max(order), 3)
            for row in owner.reshape(16, -1):
                self.assertEqual(len(set(row)), len(row))

    def test_ownership_with_lost_pages(self):
        owner, phy, order = s.population('wide')
        ready = np.ones((1, len(owner)), dtype=bool)
        history = np.zeros(ready.shape, dtype=int)
        previous = set()
        for t in range(4):
            normal = list(s.rescue_schedule('wide', t, False))
            full = list(s.rescue_schedule('wide', t, True))
            self.assertEqual(normal, [slot for slot in full if slot[0] == 0])
            normal_ids = {slot[1] for slot in normal}
            self.assertEqual(len(normal_ids), 128)
            self.assertFalse(normal_ids & previous)
            previous = normal_ids
            self.assertEqual(len(full), 256)
            self.assertEqual({slot[1] for slot in full}, set(range(256)))
            self.assertTrue(all(a[-1] <= b[-2] for a, b in zip(full, full[1:])))
            for _, user, sf, start, end in full:
                i = phy[owner == user][0]
                self.assertEqual(sf, q.ALT[i])
                self.assertGreaterEqual(1000*(end-start), q.rf(sf, q.APP[i]+24)+41000)
                self.assertLessEqual(end % 10000, 8800)
            for enabled in (False, True):
                for ids in (set(), set(range(0, 256, 3)), set(range(256))):
                    page = np.isin(owner, list(ids))[None, :]
                    tx, clash = s.pooled('surge', ready, owner, phy, order[None, :], history,
                                         t, page, np.array([enabled]), None)
                    expected = normal_ids | (ids if enabled else set())
                    self.assertFalse(clash.any())
                    self.assertEqual(set(owner[tx[0]]), expected)
                    self.assertEqual(tx.sum(), len(expected))
                    self.assertTrue((order[tx[0]] == 0).all())

    def test_whole_cell_fade(self):
        a = s.run('wide', 'surge', 1, 'burst', 2, 1710, ramp=True)
        b = s.run('wide', 'random', 1, 'burst', 2, 1710, ramp=True)
        self.assertEqual(a['totals']['offered'], 512)
        self.assertEqual(a['totals']['collisions'], 0)
        self.assertGreater(b['totals']['collisions'], 0)
        self.assertGreater(a['first_by6_pct'], b['first_by6_pct'])
        for case in ('fade', 'page_loss', 'partial', 'sensors'):
            r = s.run('wide', 'surge', 1, case, 2, 1710, ramp=True)
            for key, counts in r['shock_by_sf'].items():
                self.assertEqual(sum(counts), r['totals']['shock_'+key])


class Routing(unittest.TestCase):
    def test_compact(self):
        normal, _ = s.route_trial('ble_dual9', .10, 'none', 1710)
        compact, _ = s.route_trial('ble_dual9', .10, 'none', 1710, compact=True)
        self.assertEqual(normal['sensor_offered'], compact['sensor_offered'])
        self.assertGreater(compact['sensor_ok'], normal['sensor_ok'])

    def test_reservations(self):
        shared = s.route_budget('shared7')
        self.assertEqual(shared['tx_us'] + q.charge(8, 48) + q.charge(7, 88), 231472)
        for link in ('ble_dual7', 'ble_dual9'):
            cap = s.route_budget(link)
            self.assertEqual(cap['window_us'], cap['tx_us']*21)
        self.assertEqual(s.route_budget('ip')['tx_us'], 0)

    def test_pps_gate_and_accounting(self):
        for link in s.LINKS:
            for fault in ('none', 'pps', 'outage'):
                r, times = s.route_trial(link, 1, fault, 1710, epochs=120)
                self.assertEqual(r['sensor_blocked'], 426 if fault == 'pps' else 0)
                self.assertEqual(r['sensor_offered'] + r['sensor_blocked'], 20480)
                for name, delays in zip(('move', 'peer', 'sensor'), times):
                    self.assertEqual(len(delays), r[name+'_ok'])
                    self.assertEqual(r[name+'_offered'], r[name+'_ok'] +
                                     r[name+'_expired'] + r[name+'_open'])
                    self.assertLess(max(delays, default=0), 20 if name == 'sensor' else 10)
                if link == 'shared7':
                    self.assertGreater(r['sensor_expired'], 0)


class Delivery(unittest.TestCase):
    def test_receipt_chain(self):
        j, stats, delays = d.Job(0, 1, 1, True, 5, 7), Counter(), []
        d.deliver(j, 1, True, stats, delays)
        self.assertTrue(j.received)
        self.assertFalse(j.proved)
        for t in range(1, 4):
            d.uplink(j, t, False, stats)
        d.deliver(j, 4, True, stats, delays)
        self.assertEqual((stats['delivered'], stats['duplicate_data']), (1, 1))
        d.uplink(j, 4, True, stats)
        self.assertTrue(j.returning)
        self.assertFalse(j.proved)
        self.assertEqual((j.dest, j.due, j.sf), (0, 5, 7))
        d.deliver(j, 5, True, stats, delays)
        d.uplink(j, 5, False, stats)
        d.deliver(j, 8, True, stats, delays)
        d.uplink(j, 8, True, stats)
        self.assertTrue(j.done)
        self.assertEqual((stats['proof_custody'], stats['proved'], delays), (1, 1, [5]))

    def test_group_budget_and_carry(self):
        self.assertEqual(d.COMMIT, 24576)
        self.assertLessEqual(d.COMMIT+q.charge(9, 56)+q.charge(8, 48), q.EXTRA)
        for size in (40, 56, 88):
            s1, _ = d.trial(1710, 10, 1, 2, 3, size, True, epochs=120)
            self.assertEqual(s1['subscriber_offers'], 240*32)
            self.assertLessEqual(s1['peak_us'], q.EXTRA)
            self.assertEqual(s1['late_recovered'] > 0, size == 56)
            self.assertEqual(s1['requested'], s1['proved'] + s1['unresolved_expired'] +
                             s1['unresolved_open'])


if __name__ == '__main__':
    unittest.main()
