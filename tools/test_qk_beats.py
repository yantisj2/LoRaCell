"""Offline QK allocation and coverage checks. MIT, Jonathan Yantis."""
from collections import Counter
import unittest

import qk_beats as b


def scenario(extra=''):
    return b.Simulation(b.arguments(('--hours 1 '+extra).split()))


class BeatTests(unittest.TestCase):
    def test_rf_and_turnaround(self):
        sim = scenario()
        self.assertEqual(len(sim.home),1728)
        self.assertEqual(b.FRAME['close_us'],9576592)
        self.assertGreaterEqual(b.FRAME['min_channel_gap_us'],b.BEAT)
        self.assertLessEqual(b.q.rf(5,112)+90000,110000)
        self.assertLessEqual(b.q.rf(9,240),400000)
        for cell in sim.cells:
            role = cell['role']
            width = b.PRIMARY[role]*b.PHY[role].slot_ms*1000
            self.assertLessEqual(max(cell['page_us'],b.q.rf(cell['control_sf'],240))+90000,width)
            self.assertLessEqual(b.FRAME['tx_slots'][role]+2-(role=='SR'),9)
            self.assertLessEqual(b.q.rf(b.PHY[role].fallback,88),400000)
        # Both staging intervals fit on each BLE connection at 400 B/s.
        for role in ['SR','LR']:
            turns = [(at,w) for k,r,at,n,w in b.EVENTS if k=='R' and r.strip('<>')==role]
            (u1,w),(d,_),(u2,_) = turns
            self.assertGreater(d-u1,w)
            self.assertGreaterEqual(u2-d-w,2*560000)

    def test_extended_slot_and_lease_cap(self):
        sim = scenario('--edge-leases --elastic quiet')
        self.assertEqual(sim.frame['close_us'],b.FRAME['close_us']+80000)
        self.assertGreaterEqual(sim.frame['min_channel_gap_us'],b.BEAT)
        self.assertLessEqual(b.q.rf(7,112)+90000,150000)
        i = sim.sites['SR'][0]
        users = sim.users[i][:7]
        for u in users:
            sim.radio.estimate[u] = 3.
            sim.talk[i][u] = 3
        sim.prepare(0)
        sim.access(i,7)
        self.assertEqual(len(sim.slow),2)
        self.assertEqual(sim.stats['leases'],6)

    def test_quiet_loan_revocation_and_batch_bound(self):
        for policy in ('batch','quiet'):
            s = scenario('--elastic '+policy)
            i = s.sites['SR'][0]
            s.tick = 19
            s.burst_until[i] = 40
            s.busy_until[i] = 40
            for u in s.users[i]:
                s.free_until[u] = 40
                s.drained[u] = 1
            s.prepare(1)
            self.assertEqual(len(s.loans[i]),6 if policy=='batch' else 0)
            old = set(s.loans[i])
            s.tick = 37
            s.prepare(1)
            self.assertFalse(old.intersection(s.loans[i]))

    def test_rebalance_preserves_workload_and_seats(self):
        a = scenario('--rf terrain')
        c = scenario('--rf balanced')
        self.assertTrue(c.radio.stats['moved']>0)
        self.assertEqual(a.radio.tier,c.radio.tier)
        self.assertEqual(Counter(a.home),Counter(c.home))
        self.assertEqual(sorted(u for us in c.users for u in us),list(range(c.n)))
        def offers(sim):
            return [(p.serial,p.born,p.sender,sorted(u for users in p.targets.values() for u in users))
                    for batch in sim.traffic.values() for p in batch]
        self.assertEqual(offers(a),offers(c))
        for sim in (a,c):
            for tick in range(90):
                sim.tick = tick
                sim.prepare(tick%18)
                for users in sim.primaries:
                    self.assertLessEqual(len(set(users)&sim.reserve),1)
            self.assertEqual(sim.stats['samples'],sim.n)
        self.assertEqual(a.radio.sensors,c.radio.sensors)

    def test_clean_sensors_with_chat_disabled(self):
        s = scenario('--rf flat --sensors only --access-loss 0 --trunk-loss 0 --control-loss 0').run().summary()
        r = b.result([s])
        self.assertEqual(s.stats['samples'],34560)
        self.assertEqual(s.stats['collected'],34560)
        self.assertGreater(r['metrics']['sensor']['pct'],99)
        self.assertEqual(s.stats['gap_tx'],0)
        self.assertLessEqual(r['peak_s'],1800)
        self.assertEqual(r['metrics']['regional']['wanted'],0)

    def test_no_control_means_no_success(self):
        sim = scenario('--control-loss 1')
        sim.stop = 36
        sim.run().summary()
        self.assertTrue(sim.stats['local_wanted']>0)
        self.assertFalse(sim.stats['sensor_core'] or sim.stats['client_us'])
        self.assertFalse(any(p.heard for p in sim.posts))

    def test_no_phantom_deliveries(self):
        sim = scenario('--dl-loss 1 --rf balanced --borrow --persistence 0')
        sim.stop = 54
        r = b.result([sim.run().summary()])
        self.assertGreater(sim.stats['offered_loans'],0)
        self.assertTrue(sim.stats['gap_tx']>0)
        self.assertEqual(sum(r['metrics'][k]['delivered'] for k in b.CATEGORIES),0)
        self.assertGreater(sim.stats['sensor_core'],0)

    def test_failure_moves_to_shared_fallback(self):
        s = scenario('--rf balanced --margin-db 12')
        s.tick = 1
        for i,users in enumerate(s.users):
            if not any(u in s.reserve for u in users[:b.PRIMARY[s.cells[i]['role']]]):
                u = users[-1]
                s.source[u].append(b.Post(1,u,'local',{},1,100*b.BEAT))
                s.pending[i].add(u)
                s.fail[u] = 2
                s.retry[u] = 1
                s.prepare(1)
                self.assertIn(u,s.rescue[i])
                break
        else:
            self.fail('expected an open fallback')

    def test_late_upload_never_lends_next_due_slot(self):
        for epoch in range(10):
            for u in range(32):
                for cap in (1,2,3,4):
                    count = b.quiet_epochs(epoch*18+3,u,cap)
                    self.assertLessEqual(count,cap)
                    self.assertFalse(any(e%5==u%5 for e in range(epoch+1,epoch+1+count)))
                    if (epoch+1)%5==u%5:
                        self.assertEqual(count,0)

    def test_lending_requires_successful_quiet_report(self):
        s = scenario('--rf balanced --sensors full --borrow')
        s.stop = 54
        s.run().summary()
        self.assertEqual(s.stats['offered_loans'],0)
        self.assertGreater(s.stats['protected_up'],0)
        self.assertEqual(s.stats['samples'],3*s.n)

    def test_coverage_totals_and_unique_receptions(self):
        sim = scenario('--rf balanced --borrow --persistence 0 --margin-db 6 --copies 3')
        sim.stop = 90
        r = b.result([sim.run().summary()])
        c = r['coverage']
        self.assertEqual(sum(c[t+'_users'] for t in c['tiers']),sim.n)
        for field in ('wanted','delivered'):
            self.assertEqual(sum(v['regional'][field] for v in c['tiers'].values()),
                             r['metrics']['regional'][field])
        self.assertLessEqual(c.get('final_margin_below_zero',0),c['initial_margin_below_zero'])
        self.assertTrue(all(p.sender not in p.heard for p in sim.posts))
        self.assertEqual(len(sim.posts),len({p.serial for p in sim.posts}))


if __name__=='__main__':
    unittest.main()
