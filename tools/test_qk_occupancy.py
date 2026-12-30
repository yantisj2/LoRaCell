"""Mixed QK admission simulations. MIT, Jonathan Yantis."""
import unittest

import qk_occupancy as q


def fixture(level,case):
    sim = q.conv.scenario('dense','double',1710,simulation=q.Occupancy)
    return sim.admit(level,case,6)


class OccupancyTests(unittest.TestCase):
    def test_pressure_onset_and_release(self):
        loads = [75,74,75,75,60,59,59,90,0,0]
        self.assertEqual(list(q.admission_holds([(n,100) for n in loads])),
                         [False,False,False,True,True,True,False,True,True,False])

    def test_nested_admission_and_publishers(self):
        a = fixture(4,'fixed')
        b = fixture(6,'talkers')
        self.assertTrue(a.enrolled < b.enrolled)
        self.assertEqual(len(b.enrolled),1296)
        for i,seats in enumerate(b.users):
            r = b.cells[i]['role']
            self.assertEqual(len(b.enrolled.intersection(seats)),dict(SR=96,MR=48,LR=24)[r])
            self.assertEqual(len(b.talkers[i]),dict(SR=96,MR=8,LR=3)[r])
        for batch in b.traffic.values():
            for p in batch:
                self.assertTrue(p.sender<0 or p.sender in b.enrolled)
                for site,users in p.targets.items():
                    self.assertTrue(users and b.enrolled.issuperset(users))
                    if p.topic in q.sb.PRIVATE:
                        self.assertIn(p.sender,b.talkers[b.home[p.sender]])
                        self.assertIn(users[0],b.talkers[site])
        b.first = q.START//q.b.BEAT
        b.stop = b.first+18
        b.run().summary()
        self.assertEqual(b.stats['samples'],len(b.enrolled))
        self.assertTrue(all(not b.records[u] for u in range(b.n) if u not in b.enrolled))

    def test_full_occupancy_preserves_load(self):
        baseline = q.conv.scenario('dense','double',1710,simulation=q.load.Load)
        baseline.load(q.BASE,'mixed',6)
        full = fixture(8,'fixed')
        for sim in (baseline,full):
            sim.first = q.START//q.b.BEAT
            sim.stop = sim.first+36
            sim.run().summary()
        self.assertEqual(baseline.stats,full.stats)
        self.assertEqual(baseline.done,full.done)
        expected,observed = baseline.result(),full.result()
        for role in q.ROLES:
            windows = observed[role].pop('windows')
            self.assertEqual(sum(n for n,d in windows),expected[role]['counts']['down_tx'])
            self.assertEqual(sum(d for n,d in windows),len(full.sites[role])*
                             (4240 if role=='SR' else 2160))
        self.assertEqual(observed,expected)

    def test_volume_and_concentration(self):
        self.assertEqual(q.traffic('scaled',6),q.traffic('fixed',8))
        self.assertEqual(q.traffic('six',6),dict(SR=576,MR=288,LR=144))
        self.assertEqual(q.traffic('talkers',6),q.traffic('spread',6))
        self.assertEqual(q.senders('LR',6,'spread'),6)
        self.assertEqual(q.senders('LR',6,'paced'),3)
        self.assertEqual(q.traffic('paced',6)['LR'],24)
        self.assertEqual(q.senders('SR',6,'quiet'),0)


if __name__=='__main__':
    unittest.main()
