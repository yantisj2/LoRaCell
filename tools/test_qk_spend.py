"""Regression tests for serialized airtime layouts. MIT, Jonathan Yantis."""
import unittest

import qk_airplan as ap
import qk_beats as b
import qk_spend as sweep


def trial(mode='reach'):
    return b.Simulation(b.arguments(['--hours','1','--start-hour','18','--air-plan',mode,
                                    '--elastic','quiet','--paired-shadow']))


class Airtime(unittest.TestCase):
    def test_all_schedules_have_room_for_worst_packets(self):
        for name,p in ap.PLANS.items():
            with self.subTest(name=name):
                events,frame = ap.frame(p,b.ROW,400)
                self.assertLessEqual(frame['max_burst_us'],400000)
                self.assertGreaterEqual(frame['min_channel_gap_us'],10000000)
                self.assertEqual(frame['tx_slots'],{'SR':8,'MR':4,'LR':6})
                t = frame['start_us']
                self.assertGreaterEqual(t,sum(frame['grant_us'].values())+460000+3*90000)
                for kind,role,at,count,width in events:
                    self.assertEqual(at,t)
                    t += count*width
                    if kind=='U' and role=='SR' and p.sr_protected:
                        self.assertLessEqual(p.sr_protected,count)
                        t += p.sr_protected*(p.extended_us+frame['guard_us']-width)
                    if kind=='P':
                        control = b.PHY[role].control
                        self.assertGreaterEqual(count*width,b.q.rf(control,248 if role=='SR' else 240)+90000)
                        self.assertGreaterEqual(width,b.q.rf(b.PHY[role].sf,112 if role=='SR' else 88)+frame['guard_us'])
                self.assertEqual(t,frame['close_us'])
                self.assertLessEqual(t,9700000)
                for role in b.ROLES:
                    self.assertLess(sweep.ceiling_us(name,role),1800*b.SECOND)
        self.assertEqual(sweep.ceiling_us('base','LR'),517856320)
        with self.assertRaises(ValueError):
            ap.frame(ap.Plan(18,(7,9,10),ap.STRONG),b.ROW,400)

    def test_same_paths_and_different_access(self):
        a,c = trial(),trial('short60')
        self.assertEqual(a.radio.power,c.radio.power)
        self.assertEqual(a.radio.tier,c.radio.tier)
        self.assertEqual(a.home,c.home)
        self.assertEqual(c.a.margin_db,0)
        self.assertEqual(c.a.rx_db,0)
        for t in range(a.first,a.first+40):
            a.tick = t
            a.radio.can_schedule(1)
        c.tick = t
        c.radio.can_schedule(1)
        self.assertEqual(a.radio.shadow[1],c.radio.shadow[1])
        self.assertNotEqual(a.frame['guard_us'],c.frame['guard_us'])

    def test_double_downlink_charged_once_and_losses_shared(self):
        sim = trial()
        site = sim.sites['SR'][0]
        sender,target = sim.users[site][:2]
        sim.tick = sim.first
        sim.feedback = [{} for _ in sim.cells]
        sim.hears = lambda u: True
        calls = []
        sim.radio.pass_rf = lambda u,sf,up: calls.append(u) or False
        sim.a.dl_loss = 0
        time = sim.tick*b.BEAT
        for j in range(2):
            p = b.Post(time-1,sender,'local',{site:[target]},j,time+b.EPOCH)
            sim.enqueue_dl(b.Delivery(p,site),time,0)
        sim.send_down(site,time,200000,0,robust=True)
        self.assertEqual(calls,[target])
        self.assertEqual(sim.air[site],b.q.rf(7,108))
        self.assertEqual(sim.stats['local_tx'],2)
        self.assertEqual(sim.stats['double_down'],1)
        self.assertEqual(len(sim.feedback[site]),2)
        self.assertFalse(sim.lat['local'])

    def test_stale_gap_does_not_restart_closed_job(self):
        sim = trial('shield60')
        sim.tick = sim.first
        sim.feedback = [{} for _ in sim.cells]
        for topic in ('regional','weather','local'):
            p = b.Post(0,1,topic,{0:[0]},1,sim.tick*b.BEAT+b.EPOCH)
            job = b.Delivery(p,0,last=0,copies=sim.copy_limit(topic))
            sim.feedback[0][job] = None
            sim.gaps()
            self.assertFalse(sim.feedback[0])
            self.assertFalse(sim.request[0])

    def test_same_beat_request_and_repair_have_one_waiter(self):
        sim = trial()
        sim.feedback = [{} for _ in sim.cells]
        site = sim.sites['SR'][0]
        u,v = sim.users[site][:2]
        sim.tick = sim.first
        t = sim.tick*b.BEAT
        p = b.Post(t-1,-1,'regional',{site:[u,v]},1,t+10*b.EPOCH)
        d = b.Delivery(p,site,last=t-b.BEAT,copies=2)
        sim.feedback[site][d] = None
        sim.hears = lambda x: x==u
        sim.ul_ok = lambda *_: True
        sim.gaps()
        self.assertIn(d,sim.feedback[site])
        sim.upload(u,t,110000,primary=True)
        self.assertNotIn(d,sim.feedback[site])
        sim.send_down(site,t+200000,200000,12,robust=True)
        self.assertEqual(list(sim.feedback[site]),[d])
        self.assertEqual(d.copies,3)

    def test_trimmed_relay_reservations(self):
        sim = trial('trim')
        sizes = list(sim.frame['parcel_bytes'].values())
        self.assertEqual(sizes,[216,216,120,120,144,144])
        for kind,role,at,_,w in sim.events:
            if kind=='R':
                size = sim.frame['parcel_bytes'][at]
                self.assertEqual(w,b.q.rf(7 if 'SR' in role else 9,size)+90000)

    def test_private_repeat_does_not_depend_on_reception(self):
        sim = trial()
        sim.repeat_weak = True
        site = sim.sites['SR'][0]
        sender,u = sim.users[site][:2]
        sim.radio.estimate[u] = 2
        sim.tick = sim.first
        t = sim.tick*b.BEAT
        sim.hears = lambda u: True
        sim.radio.pass_rf = lambda *_: True
        sim.a.dl_loss = 0
        for failed in (False,True):
            p = b.Post(t-1,sender,'local',{site:[u]},1,t+10*b.EPOCH)
            sim.receive_down(b.Delivery(p,site),0,t,1,7,failed,{})
            self.assertEqual(u in p.heard,not failed)
        self.assertEqual(len(sim.dl[site]),2)
        self.assertTrue(all(x[0]==t+2*b.BEAT for x in sim.dl[site]))

    def test_operating_limits(self):
        sim = trial('shield60')
        sim.stop = sim.first+54
        r = b.result([sim.run().summary()])
        self.assertGreater(r['counts']['double_down'],0)
        self.assertGreater(r['metrics']['weak_private']['wanted'],0)
        self.assertTrue(all(peak<=sweep.ceiling_us('shield60',role)/b.SECOND
                            for role,peak in r['role_peak_s'].items()))
        self.assertLessEqual(r['metrics']['weak_private']['delivered'],r['metrics']['weak_private']['wanted'])


if __name__=='__main__':
    unittest.main()
