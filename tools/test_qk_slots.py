"""Repacked control and service regressions. MIT, Jonathan Yantis."""
from collections import Counter
from dataclasses import replace
import unittest

import qk_slots as s
from qk_slots import b, conv


class Frames(unittest.TestCase):
    def test_worst_case_grants_and_management(self):
        for name,plan in s.PLANS.items():
            for phase in range(18):
                with self.subTest(name=name,phase=phase):
                    events,f = s.build(plan,phase)
                    compact = phase%6 and plan.pack
                    self.assertEqual(f['start_us'],1474448 if compact else 1548176)
                    self.assertEqual(f['start_us'],730000+sum(f['grant_budget_us'].values()))
                    self.assertEqual(f['guard_us'],30000)
                    self.assertEqual(len(f['parcel_bytes']),8)
                    self.assertLessEqual(f['close_us'],9700000)
                    self.assertGreater(f['min_channel_gap_us'],10000000)
                    self.assertLessEqual(f['max_burst_us'],400000)
                    t = f['start_us']
                    positions = Counter()
                    for k,r,at,n,width in events:
                        self.assertEqual(at,t)
                        t += n*width
                        positions[k,r] += n
                        if k=='W':
                            extra = f['extra_bytes'][f['sr_wave_us'].index(at)]
                            self.assertEqual(width-sum(s.LAYOUT.lengths),
                                             b.q.rf(7,extra)+30000 if extra else 0)
                        else:
                            self.assertLessEqual(width,430000)
                        if k=='R':
                            self.assertEqual(f['parcel_bytes'][at],216)
                        if k=='S':
                            self.assertGreaterEqual(width,b.q.rf(f['catchup_sf'][r],88)+30000)
                    self.assertEqual(t,f['close_us'])
                    for role in b.ROLES:
                        self.assertEqual(positions['P',role]+positions['S',role],b.PRIMARY[role])
                        self.assertEqual(positions['S',role],int(plan.recover and phase in b.ROWS))
                    self.assertEqual(positions['D','SR'],6)
        with self.assertRaises(ValueError):
            s.build(replace(s.PLANS['strong'],tail=True),1)

    def test_short_slot_and_recovery_cost(self):
        for policy,full,compact in [('prior',9665872,9665872),('protect',9665872,9662144),
                                    ('strong',9665872,9693712)]:
            self.assertEqual(s.build(s.PLANS[policy],6)[1]['close_us'],full)
            self.assertEqual(s.build(s.PLANS[policy],1)[1]['close_us'],compact)
        self.assertEqual(b.q.rf(7,72)+s.GUARD,70000)
        self.assertGreater(b.q.rf(7,104)+s.GUARD,70000)

    def test_dual_centers(self):
        for tick in range(18):
            schedule = b.profiles.fixture_schedule(3)
            sensor = schedule.slots(tick)[9]
            for position in range(6):
                centers = {conv.uplink_center(3,tick,w,position) for w in range(3)}
                self.assertEqual(len(centers),3)
                self.assertNotIn(sensor,centers)
                self.assertFalse((centers|{sensor}) & set(schedule.slots(tick+1)))


class Service(unittest.TestCase):
    def test_base_matches_quiet(self):
        def run(cls):
            model = conv.scenario('wide','double',1710,simulation=cls)
            if cls==s.Slots:
                model.setup('base',3)
            else:
                model.configure('quiet',3,6,.05,6)
            model.first = 18*360
            model.stop = model.first+30
            return model.run().summary()
        before,after = run(s.ctl.Control),run(s.Slots)
        self.assertEqual(before.lat,after.lat)
        for key,value in before.stats.items():
            self.assertEqual(value,after.stats[key],key)

    def test_grants_custody_and_reading_conservation(self):
        sims = []
        for name in ('base','protect','strong','focused'):
            sim = conv.scenario('dense','double',1710,simulation=s.Slots).setup(name,6)
            sim.first = 18*360
            sim.stop = sim.first+130
            sim.run().summary()
            sims.append(sim)
            c = sim.stats
            self.assertEqual(c['samples'],c['sensor_overwritten']+c['collected']+
                             sum(map(len,sim.records)))
            self.assertEqual(c['samples'],sims[0].stats['samples'])
            self.assertEqual(c['accepted'],c['confirmed']+c['pending_ack'])
            self.assertEqual(c['weak_eligible'],sims[0].stats['weak_eligible'])
            self.assertEqual(sim.waits,sims[0].waits)
            self.assertGreater(c['challenges'],0)
            self.assertEqual(c['decoded_blocked'],0)
            self.assertEqual(sim.policy,'quiet')
            self.assertEqual(sim.period,6)
            if name!='base':
                self.assertGreater(c['catchup_collected'],0)
                self.assertGreater(c['dual_readings'],0)
                self.assertGreater(c['later_sr'] if name=='focused' else c['guard_copies'],0)
            self.assertEqual(c['extra_slots'],6*(130-22) if name=='protect' else 0)
        self.assertGreater(sims[1].stats['extra_posts'],0)

    def test_one_message_in_short_slot(self):
        sim = conv.scenario('dense','double',1710,simulation=s.Slots).setup('protect',0)
        i = sim.sites['SR'][0]
        u = sim.users[i][-1]
        sim.hears = lambda u:True
        sim.audit = lambda u:None
        sim.ul_ok = lambda u,sf:True
        sim.seen[u] = sim.tick = sim.first
        now = sim.first*b.BEAT+10000
        for k in range(2):
            sim.source[u].append(b.Post(now-100,u,'local',{i:(1,)},k,now+b.EPOCH))
        sim.dual = set()
        sim.extra_time = now
        sim.upload(u,now,70000,express_sf=7)
        self.assertEqual(sim.stats['extra_posts'],1)
        self.assertEqual(len(sim.source[u]),1)
        self.assertEqual(sim.stats['client_us'],b.q.rf(7,64))


if __name__=='__main__':
    unittest.main()
