"""Offline QK v1 observer invariants. MIT, Jonathan Yantis."""
import unittest

import qk_access_review as a
import qk_crowd_review as crowd


class AccessReview(unittest.TestCase):
    def test_one_branch_hour(self):
        rows = list(a.layout())
        self.assertAlmostEqual(sum(r['s_h'] for r in rows),3600)
        self.assertAlmostEqual(sum(r['s_h'] for r in rows[:2]),535.22496)

    def test_contention_limits(self):
        for sf in (5,7,9,10):
            idle = a.contention(sf,40,0)
            self.assertEqual(idle['aloha_pct'],90)
            self.assertEqual(idle['slotted_pct'],90)
            self.assertEqual(idle['dedicated_pct'],85.5)
            equal = a.contention(sf,40,idle['equal_aloha_h'])
            self.assertAlmostEqual(equal['aloha_pct'],equal['dedicated_pct'],places=3)
            self.assertLess(a.contention(sf,40,20)['aloha_pct'],90)
        with self.assertRaises(ValueError):
            a.contention(9,40,50000)
        with self.assertRaises(ValueError):
            a.contention(9,40,10,1)

    def test_passive_accounting(self):
        def sample(cls):
            sim = a.conv.scenario('dense','double',1710,simulation=cls).select('resident','packed',6)
            sim.first = a.v1.occ.START//a.b.BEAT
            sim.stop = sim.first+36
            sim.run().summary()
            return sim
        original = sample(a.v1.GrantAudit)
        observed = sample(a.Observer)
        self.assertEqual(original.stats,observed.stats)
        self.assertEqual(original.result(),observed.result())
        self.assertEqual(original.meter,observed.meter)
        self.assertEqual(original.done,observed.done)
        totals = a.audit(observed)
        self.assertGreater(totals['SR']['collisions'],0)

    def test_changes_only_in_separate_experiments(self):
        scores = []
        for cls in (a.Observer,crowd.OneLease,crowd.AccessOnly):
            m = a.conv.scenario('dense','double',1710,simulation=cls).select('busy','packed',6)
            m.first = a.v1.occ.START//a.b.BEAT
            m.stop = m.first+36
            m.run().summary()
            a.audit(m)
            scores.append(m.result()['SR']['counts']['offers'])
            if cls is a.Observer:
                self.assertEqual(m.stats['extra_assignments'],0)
            else:
                self.assertGreater(m.stats['extra_assignments'],0)
                for i in m.added:
                    self.assertEqual(len(m.allocated[i]),1)
                    self.assertEqual(m.cells[i]['role'],'SR')
        self.assertEqual(len(set(scores)),1)


if __name__=='__main__':
    unittest.main()
