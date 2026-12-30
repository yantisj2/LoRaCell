"""Shared QK-TDMA rescue experiments. Copyright (c) 2026 Jonathan Yantis. MIT."""
from collections import Counter
import unittest
from unittest.mock import patch

import loracell_fallback as fb
from loracell_fallback import lc, b, B, S


def build(policy,seed=1710):
    a=fb.Run(policy)
    e=a.event()
    m=lc.conv.scenario('dense','double',seed,simulation=fb.Rescue).scenario(e.case())
    return m.setup_spare(e).events_setup(e.service,e.episodes).configure_rescue(a)


def short_run(policy):
    m=build(policy)
    m.stop=m.first+108
    with patch.object(lc.frame.packed,'grant_size',fb.pr.priority_grant):
        m.run().summary()
    lc.audit(m)
    return m


class SharedFallback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m=short_run('dual')

    def test_time_and_radio_geometry(self):
        m=self.m
        self.assertEqual(fb.AIR,209408)
        self.assertEqual(fb.SLOT-fb.AIR,30000)
        self.assertEqual(fb.CONTROL-fb.MAP,90000)
        self.assertLess(max(fb.AIR,fb.MAP),400000)
        for k in range(18):
            events=lc.timetable(m.case,m.shapes,k)
            self.assertTrue(lc.check(m.case,events))
            original=list(events)
            for role in b.ROLES:
                for early,dual in ((False,False),(True,False),(True,True)):
                    extra=fb.overlay(events,role,(fb.TRAIN if early else fb.STARTS)[role],True,early,dual)
                    self.assertTrue(all(t>=m.shapes[k][1]['start_us'] and t+w<=9700000
                                        for _,_,t,_,w in extra))
                    self.assertEqual(events,original)
                clash=next(t for kind,r,t,_,_ in events if kind=='D' and r==role)
                with self.assertRaises(AssertionError):
                    fb.overlay(events,role,[clash])

    def test_extra_hop_centers(self):
        for i in (0,1,2,3,16,23):
            prev=set()
            for t in range(6120,6200):
                slots=set(fb.centers(i,t))
                self.assertEqual(len(slots),6)
                self.assertFalse(slots.intersection(prev))
                self.assertFalse(slots.intersection(b.profiles.fixture_schedule(i).slots(t)))
                prev=slots

    def test_control_cadence_and_air(self):
        m=self.m
        self.assertEqual(m.period,6)
        self.assertEqual(m.rescue_period,1)
        maps=sum(1+(m.cells[i]['role']!='SR') for i in m.support)*(m.stop-m.first)
        self.assertGreater(maps,0)
        self.assertEqual(m.diag['maps'],maps)
        self.assertEqual(m.diag['map_us'],maps*fb.MAP)
        self.assertEqual(m.diag['pool_us'],fb.AIR*sum(m.attempts.values()))
        self.assertGreater(len(m.won),0)
        self.assertTrue(m.won<=m.alarms)
        self.assertTrue(m.won<=m.ups.keys())
        self.assertFalse(m.alarms.intersection(m.receipts))
        self.assertEqual(len(m.landed),m.stats['sensor_core'])
        self.assertEqual(m.stats['samples'],len(m.enrolled)*6)
        for p,t in m.alarm_done.items():
            self.assertTrue(p.born<m.ups[p]<=t<p.expires)

    def test_no_loss_of_weak_clients_or_full_schedules(self):
        a=build('base')
        for name in ('pool','pair-pool','grant','sparse','long-early'):
            m=build(name)
            self.assertEqual((m.period,m.radio.margin,m.radio.rx),(6,0,0))
            self.assertEqual(m.authorized,a.authorized)
            self.assertEqual(m.radio.power,a.radio.power)
            self.assertEqual(m.traces.keys(),a.traces.keys())
            self.assertEqual(Counter(p.sender for p in m.alarms),Counter(p.sender for p in a.alarms))
            self.assertEqual({p.expires-p.born for p in m.alarms},
                             {(1800 if name.startswith('long-') else 180)*S})
            if name.startswith('pair-'):
                self.assertEqual(set(Counter((m.home[p.sender],p.born) for p in m.alarms).values()),{2})

    def test_duplicate_and_collision_accounting(self):
        m=short_run('pair-early')
        self.assertGreater(m.diag['pool_collisions'],0)
        self.assertGreater(m.diag['pool_duplicate'],0)
        self.assertEqual(m.period,6)
        self.assertTrue(all(u in m.authorized[m.home[u]] for u in m.traces))
        self.assertGreaterEqual(m.stats['collision_attempts'],m.diag['pool_collisions'])

    def test_grant_alone_never_restores_missing_time(self):
        m=short_run('grant')
        self.assertEqual(m.diag['late_relocks'],0)
        self.assertEqual(m.period,6)
        self.assertTrue(all(2 in trace for trace in m.traces.values()))

    def test_catalog(self):
        panel=list(fb.study())
        self.assertEqual(len(panel),len(dict(panel)))
        self.assertTrue(all(k.policy in fb.POLICIES and 0<n<=len(lc.SEEDS) for k,n in panel))


if __name__=='__main__':
    unittest.main()
