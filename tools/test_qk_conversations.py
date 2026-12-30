"""QK conversation scheduling regressions. MIT, Jonathan Yantis."""
import unittest
from collections import Counter, defaultdict, deque

import qk_conversations as c
import qk_beats as b


class Timeline(unittest.TestCase):
    def test_interleaving_and_conservative_airtime(self):
        for name,layout in c.CASES.items():
            with self.subTest(plan=name):
                events,frame = c.timeline(layout)
                self.assertEqual(frame['guard_us'],30000)
                self.assertLessEqual(frame['close_us'],9700000)
                self.assertGreater(frame['min_channel_gap_us'],10000000)
                self.assertLessEqual(frame['max_burst_us'],400000)
                self.assertEqual(len(frame['parcel_bytes']),8 if layout and layout.double else 6)
                self.assertEqual(set(frame['parcel_bytes'].values()),{216})
                if not layout:
                    continue
                t = frame['start_us']
                for kind,role,at,n,width in events:
                    self.assertEqual(t,at)
                    t += n*width
                    if kind=='W':
                        self.assertEqual(width,sum(layout.lengths))
                    if kind=='R':
                        self.assertEqual(width,b.q.rf(7 if 'SR' in role else 9,216)+30000)
                        self.assertIn(at,frame['parcel_bytes'])
                self.assertEqual(t,frame['close_us'])
                for role in b.ROLES:
                    self.assertLess(c.ceiling_us(layout,role),1800*b.SECOND)
                    self.assertEqual(sum(n for k,r,_,n,_ in events if r==role and k=='P'),b.PRIMARY[role])
                    self.assertEqual(sum(n for k,r,_,n,_ in events if r==role and k=='S'),int(role in layout.catchup))
                self.assertEqual(sum(n for k,r,_,n,_ in events if k=='D' and r=='SR'),6)

    def test_early_relay_causality(self):
        layout = c.CASES['forward']
        events,frame = c.timeline(layout)
        relay = [(r,t,t+w) for k,r,t,n,w in events if k=='R']
        self.assertEqual([r for r,_,_ in relay],['SR>','LR>','SR>','LR>','<LR','<SR'])
        stage = 28000
        self.assertEqual(c.FAST_BPS*stage,224*b.SECOND)
        for index in (0,2,4):
            self.assertGreaterEqual(relay[index+1][1]-relay[index][2],stage)
        self.assertGreaterEqual(relay[4][1]-relay[3][2],100000)
        self.assertGreaterEqual(frame['sr_wave_us'][2]-relay[5][2],stage)
        self.assertLess(relay[3][1]-relay[2][2],560000)
        with self.assertRaises(ValueError):
            c.timeline(c.GRANT,100)

    def test_active_hops(self):
        previous = set()
        for tick in range(35):
            for position in range(7):
                now = {c.uplink_center(3,tick,w,position) for w in range(3)}
                self.assertEqual(len(now),3)
                self.assertFalse(previous & now)
            previous = set(b.profiles.fixture_schedule(3).slots(tick))

    def test_two_end_to_end_relay_chains(self):
        events,f = c.timeline(c.CASES['double'])
        turns = [(r,t,t+w) for k,r,t,n,w in events if k=='R']
        self.assertEqual([r for r,t,end in turns],['SR>','LR>','<LR','<SR']*2)
        self.assertEqual(f['tx_slots'],{'SR':8,'MR':5,'LR':7})
        for j in (0,4):
            self.assertGreaterEqual(turns[j+1][1]-turns[j][2],28000)
            self.assertGreaterEqual(turns[j+2][1]-turns[j+1][2],100000)
            self.assertGreaterEqual(turns[j+3][1]-turns[j+2][2],28000)
        self.assertEqual(f['close_us'],9602144)

    def test_repeat_load_changes_only_private_offers(self):
        import qk_capacity
        model = c.scenario('dense','double',1710)
        def census():
            return Counter((p.topic,p.sender,t//18) for t,posts in model.traffic.items() for p in posts)
        initial = census()
        qk_capacity.multiply(model,2)
        self.assertEqual(census(),Counter({k:n*(2 if k[0] in ('local','routed') else 1)
                                           for k,n in initial.items()}))


class Active(unittest.TestCase):
    def test_lease_with_failed_or_successful_first_copy(self):
        for first_ok in (True,False):
            sim = c.Conversation.__new__(c.Conversation)
            sim.airlog = None
            sim.layout = c.GRANT
            sim.held = defaultdict(list)
            sim.replays = {}
            sim.stats = Counter()
            sim.guard = 30000
            sim.source = [deque([b.Post(1,0,'local',{0:(1,)},1,100)])]
            outcomes = iter([first_ok,True])
            sim.ul_ok = lambda u,sf:next(outcomes)
            accepted = []
            sim.accept_posts = lambda *a:accepted.append(a)
            sim.leased_batch(0,2,86896,7)
            sim.leased_batch(0,3,86896,7)
            self.assertEqual(len(accepted),1)
            self.assertEqual(sim.stats['blind_uplink'],1)
            self.assertEqual(sim.stats['client_us'],2*b.q.rf(7,64))
            self.assertTrue(sim.held[0][0][1])
            self.assertFalse(sim.replays)

    def test_passive_listener_gets_no_transmit_authority(self):
        s = c.scenario('hot','forward',1711)
        s.tick = s.first
        s.heard = [False]*s.n
        s.seen[0] = s.tick
        # A prior grant failure cannot be resampled.
        self.assertFalse(s.receives(0))
        s.radio.no_timing[0] = s.tick
        s.radio.pass_rf = lambda u,sf,up:True
        s.a.control_loss = 0.
        self.assertTrue(s.receives(0))
        self.assertTrue(s.receives(0))
        self.assertFalse(s.hears(0))
        self.assertEqual(s.stats['passive_grant_trials'],1)

    def test_reference_and_cross_have_same_sources_and_times(self):
        a = c.scenario('hot','reference',1710)
        d = c.scenario('cross','forward',1710)
        def offers(s):
            return [(p.born,p.sender) for group in s.traffic.values() for p in group if s.venue_offer(p)]
        self.assertEqual(offers(a),offers(d))
        self.assertTrue(offers(a))
        for batch in d.traffic.values():
            for p in batch:
                if d.venue_offer(p):
                    self.assertEqual(p.topic,'routed')
                    site = d.home[p.sender]
                    dest = next(iter(p.targets))
                    for _ in range(4):
                        site = d.bridge.next[site,dest][1]
                    self.assertEqual(site,dest)


if __name__=='__main__':
    unittest.main()
