"""QK guard sweep consistency checks. MIT, Jonathan Yantis."""
from contextlib import redirect_stderr
import io
import unittest

import qk_airplan as ap
import qk_beats as b
import qk_guard as g
import qk_guard_runs as runs


class GuardTiming(unittest.TestCase):
    def test_periodic_blocking_across_intervals(self):
        for start in range(23):
            for cost in range(1,30):
                t = start
                left = cost
                while left:
                    if t%10>=3:
                        left -= 1
                    t += 1
                self.assertEqual(g.service(start,cost,10,3),t)
        self.assertEqual(g.service(8,27,10,0),35)

    def test_one_oscillator_hold_and_fifo_wire_time(self):
        hv4 = g.commands(g.BOARDS['HV4'],'RX-TX')
        self.assertEqual(len(hv4),14)
        self.assertEqual(hv4[2][0],(216+3)*4)
        self.assertEqual(hv4[-2][0],(216+2)*4)
        for name,board in g.BOARDS.items():
            for direction in g.DIRECTIONS:
                with self.subTest(board=name,turn=direction):
                    warm = g.commands(board,direction)
                    rc = g.commands(board,direction,False)
                    self.assertEqual(warm[:-1],rc[:-1])
                    self.assertEqual(warm[-1][1],105 if direction.endswith('TX') else 62)
                    self.assertEqual(rc[-1][1]-warm[-1][1],5021)

    def test_phase_pairing_and_deadline(self):
        args = ('HV4','event_warm','stalls','RX-TX',600,1710,8000,2000,1000)
        r = g.report(*args)
        times = g.durations(*args)
        self.assertEqual(r['late_10ms'],sum(t>10000 for t in times))
        self.assertGreater(r['late_10ms'],0)
        self.assertEqual(r['late_15ms'],0)
        fixed = g.report(*args,locked=True)
        self.assertEqual(fixed['score'],'three_late')
        for guard in g.GUARDS:
            key = 'late_%dms'%guard
            self.assertLessEqual(fixed[key],r[key])
        self.assertEqual(sorted(g.durations(*args,beat=0)),times)
        self.assertEqual(g.durations(*args[:-1],reserve_us=0),[t-1000 for t in times])

    def test_ordinary_work_and_long_host_pause(self):
        def times(path,load,**kwargs):
            return g.durations('T096',path,load,'RX-TX',500,1729,**kwargs)
        warm = times('event_warm','quiet')
        self.assertEqual(warm,times('event_warm','heavy',ble_us=(7500,0)))
        self.assertLess(max(warm),min(times('event_rc','quiet')))
        self.assertLess(max(times('event_rc','quiet')),min(times('poll_rc','quiet')))
        self.assertGreater(max(times('event_warm','stalls',pause_us=20000)),20000)


class GuardSchedule(unittest.TestCase):
    def test_reproducible_layout(self):
        old = ap.PLANS['shield60']
        cfg = b.arguments(['--air-plan','shield60','--guard-case','60','12','4'])
        self.assertEqual(old,b.data_plan(cfg))
        self.assertEqual(ap.frame(old,b.ROW,400)[1]['close_us'],9611680)
        for case in runs.CASES:
            cfg.guard_case = case
            plan = b.data_plan(cfg)
            events,frame = ap.frame(plan,b.ROW,400)
            self.assertEqual(frame['guard_us'],1000*case[0])
            self.assertEqual(frame['grant_us'],ap.frame(old,b.ROW,400)[1]['grant_us'])
            self.assertEqual(frame['tx_slots'],{'SR':8,'MR':4,'LR':6})
            self.assertLessEqual(frame['close_us'],9700000)
            self.assertGreater(frame['min_channel_gap_us'],10000000)
            self.assertLessEqual(frame['max_burst_us'],400000)
            self.assertEqual([n for k,r,t,n,w in events if (k,r)==('U','SR')],[case[1]])
        self.assertEqual(old.guard_ms,60)
        self.assertEqual(old.sr_protected,4)

    def test_reject_bad_counts_overfull_and_slow_ble(self):
        for params in ([],['--air-plan','shield60','--ble-Bps','0'],
                       ['--air-plan','shield60','--ble-Bps','100']):
            with redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                b.arguments(params+['--guard-case','30','24','8'])
        for case in ('0 12 4','30 12 12','60 24 8','30 35 6'):
            with redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                b.arguments(['--air-plan','shield60','--guard-case',*case.split()])

    def test_venue_configuration(self):
        sim = runs.scenario('wide',1710,30,24,8)
        self.assertEqual(sim.frame['close_us'],9515744)
        self.assertEqual(sim.a.guard_case,[30,24,8])
        self.assertEqual((sim.a.margin_db,sim.a.rx_db,sim.a.talkers),(0,0,0))


if __name__=='__main__':
    unittest.main()
