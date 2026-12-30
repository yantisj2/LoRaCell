# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Schedule, replay and accounting tests for the extender experiment."""
import csv
import io
from unittest import TestCase
from unittest.mock import patch

import loracell_idle as sim
import loracell_idle_report as report


def sample(plan):
    run=sim.op.shared.run_model
    with (patch.object(sim.op.shared,'run_model',lambda *a:run(*a,beats=36)),
          patch.object(sim,'measure',lambda m,n,s:m)):
        return sim.simulate(('home3',plan,sim.SEEDS[0]))


class IdleTests(TestCase):
    def test_no_advance_information(self):
        schedule=sim.PLANS['standby30']
        self.assertEqual(sim.standby(schedule,1,False,False,3),(False,False))
        self.assertEqual(sim.standby(schedule,1,False,True,3),(True,False))
        self.assertEqual(sim.standby(schedule,2,True,False,3),(True,True))
        self.assertEqual(sim.standby(schedule,3,False,False,3),(True,True))
        for s in sim.PLANS.values():
            for beat in (0,6,12,18):
                self.assertEqual(sim.standby(s,beat,False,False,3),(True,True))
        with self.assertRaises(ValueError):
            sim.Schedule(4,3)

    def test_protected_alarm_cadence(self):
        for plan in ('guard10','safe30'):
            s=sim.PLANS[plan]
            for beat in range(6):
                self.assertEqual(sim.standby(s,beat,False,False,-1),(True,True))
            self.assertEqual(sim.standby(s,1,False,False,2),(True,False))
            self.assertEqual(sim.standby(s,1,True,False,2),(True,plan=='guard10'))

    def test_local_names_and_batch_budget(self):
        self.assertEqual([sim.label_bytes(n) for n in (0,1,3,4,5,20)],[0,1,1,1,2,5])
        with self.assertRaises(ValueError):
            sim.label_bytes(-1)
        data=sim.t.tr.COST[sim.t.tr.DATA]
        self.assertEqual(24+4*data,216)
        self.assertEqual((216-24-4)//data,3)
        for sf in (7,9):
            self.assertEqual(sim.link_airtime(sf,52),sim.rf(sf,24))
            self.assertEqual(sim.link_airtime(sf,216),sim.rf(sf,216))

    def test_live_clock_and_control(self):
        m=sample('standby30')
        self.assertGreater(m.cost['warm'],0)
        self.assertGreater(m.cost['silent'],0)
        self.assertEqual(sum(m.control_beats.values())+m.cost['silent'],36*len(sim.LEAVES))
        self.assertTrue(all(m.control_beats[i]>=12 for i in sim.LEAVES))
        self.assertTrue(all(not m.hears(u) and not m.receives(u)
                            for i in m.silent for u in m.talkers[i]))
        merged=sample('joint10')
        self.assertEqual(merged.cost['rescue_us'],6*len(merged.alarm_sites)*sim.MAP)
        self.assertEqual(merged.frame['grant_sf']['SR'],9)
        self.assertEqual(merged.cost['silent'],0)

    def test_status_replay(self):
        a=sample('base')
        b=sample('status24')
        self.assertIs(sim.t.tr.rf,sim.rf)
        c=a.router.c
        delta=c['network_status_us']-c['network_short_us']
        self.assertGreater(delta,0)
        self.assertEqual(c['rf_tx'],b.router.c['rf_tx'])
        self.assertEqual(a.stats['relay_us']-b.stats['relay_us'],delta)
        self.assertEqual(a.done,b.done)
        self.assertEqual(a.landed,b.landed)

    def test_replay_summary_and_validate_inputs(self):
        with (report.DOCS/'loracell-idle-seeds.csv').open() as f:
            rows=list(csv.DictReader(f))
        output=io.StringIO()
        report.report(rows,output)
        self.assertEqual(output.getvalue(),(report.DOCS/'loracell-idle.csv').read_text())
        for altered in (rows[:-1],rows+[rows[0]], [dict(rows[0],resident_trace='bad')]+rows[1:]):
            with self.assertRaises(AssertionError):
                report.audit(altered)
