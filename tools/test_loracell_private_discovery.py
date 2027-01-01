# Copyright (c) 2027 Jonathan Yantis. MIT.
from dataclasses import replace
import unittest

import loracell_private_discovery as d
import loracell_site_beacons as public
from qk_dwell import CENTERS


def clock(us):
    return d.Fix(us, 0, 1, True)


class PrivateDiscovery(unittest.TestCase):
    def setUp(self):
        self.site = d.fixture(4)
        self.tx = d.Tower(self.site)
        self.rx = d.Search([self.site])
        self.slot = self.rx.plan(clock(31*d.BEAT))
        self.first = self.tx.emit(32, 7)

    def receive(self, slot, packet):
        return self.rx.observe(clock(slot.close_us), slot.center, packet, slot.beat*d.BEAT)

    def pair(self):
        self.assertEqual(self.receive(self.slot, self.first), self.site.identity)
        self.assertIsNone(self.rx.confirmed)
        next_slot = self.rx.plan(clock(self.slot.close_us))
        self.receive(next_slot, self.tx.emit(33, 7, self.first.tag))
        self.assertEqual(self.rx.confirmed, next_slot)
        return public.JoinWindow(self.site.identity, 1, 1, 33, public.Admission(), True, True)

    def candidate(self, page, us=33*d.BEAT + 1_200_000, error=5, boot=7):
        return self.rx.admission_candidate(clock(us), page, boot=boot, generation=1, error_us=error)

    def test_current_grant_required_in_both_service_windows(self):
        page = self.pair()
        for bad in (None, replace(page, verified=False), replace(page, beat=32),
                    replace(page, clock_valid=False), replace(page, site=(5, 34, 1)),
                    replace(page, policy=public.Admission('closed')),
                    replace(page, policy=public.Admission(paused=True))):
            self.assertIsNone(self.candidate(bad))
        for bound in (None, -1, 6):
            self.assertIsNone(self.candidate(page, error=bound))
        for offset in (1_200_000, 6_200_000):
            self.assertEqual(self.candidate(page, 33*d.BEAT + offset), self.site.identity)
        self.assertIsNone(self.candidate(page, 34*d.BEAT))
        self.assertIsNone(self.candidate(page))

    def test_context_reset(self):
        page = self.pair()
        self.assertIsNone(self.candidate(page, boot=8))
        self.assertIsNone(self.candidate(page))

    def test_stale_clock_and_unknown_bounds(self):
        now = clock(self.slot.close_us)
        for bad in (None, replace(now, pps_valid=False), replace(now, age_us=1_000_000),
                    replace(now, age_us=-1), replace(now, bound_us=None), replace(now, bound_us=501)):
            rx = d.Search([self.site])
            self.assertIsNone(rx.plan(bad))
            slot = rx.plan(clock(31*d.BEAT))
            self.assertIsNone(rx.observe(bad, slot.center, self.first, 32*d.BEAT))
            self.assertIsNone(rx.capture)
        page = self.pair()
        self.assertIsNone(self.rx.plan(None))
        self.assertIsNone(self.candidate(page))

    def test_replay_wrong_key_and_forgery(self):
        wrong = replace(self.site, key=bytes(32))
        for bogus in (d.Tower(wrong).emit(32, 7), d.Tower(d.fixture(3)).emit(32, 7),
                      d.Tower(replace(self.site, generation=2)).emit(32, 7),
                      d.Tower(replace(self.site, network=35)).emit(32, 7),
                      self.tx.emit(31, 7), replace(self.first, boot=8),
                      replace(self.first, tag=b''), replace(self.first, previous=bytes(32)),
                      b'public hint', None):
            rx = d.Search([self.site])
            slot = rx.plan(clock(31*d.BEAT))
            self.assertIsNone(rx.observe(clock(slot.close_us), slot.center, bogus, 32*d.BEAT))
            self.assertIsNone(rx.capture)

    def test_no_reuse_or_skipped_capture(self):
        self.receive(self.slot, self.first)
        following = self.rx.plan(clock(33*d.BEAT))
        self.receive(following, self.tx.emit(34, 7, self.first.tag))
        self.assertIsNone(self.rx.confirmed)
        self.assertIsNone(self.receive(following, self.tx.emit(34, 7, self.first.tag)))
        self.assertIsNone(self.rx.plan(clock(31*d.BEAT)))

    def test_mismatched_report_or_reboot(self):
        for report in (self.tx.emit(33, 8, self.first.tag), self.tx.emit(33, 7, bytes(32))):
            self.rx = d.Search([self.site])
            self.receive(self.rx.plan(clock(31*d.BEAT)), self.first)
            self.receive(self.rx.plan(clock(self.slot.close_us)), report)
            self.assertIsNone(self.rx.confirmed)

    def test_physical_slot(self):
        for center, launch in ((self.slot.center, 32*d.BEAT + d.LATE + 1),
                               (self.slot.center, None), (-1, 32*d.BEAT)):
            rx = d.Search([self.site])
            rx.plan(clock(31*d.BEAT))
            self.assertIsNone(rx.observe(clock(self.slot.close_us), center, self.first, launch))

    def test_bounded_search_order_and_local_choice(self):
        sites = [d.fixture(i) for i in range(1, 9)]
        for bad in ([], sites+[d.fixture(9)], [self.site, replace(self.site, generation=2)]):
            with self.assertRaises(ValueError):
                d.Search(bad)
        left, right = d.Search(sites), d.Search(sites[::-1])
        seen = set()
        fix = clock(0)
        for _ in sites:
            slot = left.plan(fix)
            self.assertEqual(slot, right.plan(fix))
            seen.add(slot.site)
            fix = clock(slot.close_us)
            for rx in (left, right):
                rx.observe(fix, slot.center, None)
        self.assertEqual(seen, set(sites))
        slot = left.plan(fix)
        left.observe(clock(slot.close_us), slot.center, d.Tower(slot.site).emit(slot.beat, 2),
                     slot.beat*d.BEAT)
        self.assertEqual(left.plan(clock(slot.close_us)).site, slot.site)

    def test_full_permutation_and_sliding_dwell(self):
        schedule = self.tx.schedule
        self.assertEqual(schedule.block(1)[:4], (8, 6, 40, 2))
        self.assertNotEqual(self.tx.verifier, schedule.timing)
        previous = set()
        for beat in range(128):
            if beat % 32 == 0:
                self.assertCountEqual(schedule.block(beat//32), CENTERS)
            slots = schedule.slots(beat)
            self.assertEqual(len(slots), len(set(slots)))
            self.assertTrue(previous.isdisjoint(slots))
            self.assertEqual(slots[0], self.tx.listen(beat).center)
            self.assertLessEqual(d.QK[beat % 18], 400_000)
            previous = set(slots)

    def test_unlisted_site_and_scoped_match(self):
        net = d.Network(5, 34, 1, self.site.key)
        rx = d.Search(net)
        slot = rx.plan(clock(31*d.BEAT))
        self.assertIsNone(slot.site)
        tx = d.Tower(net.source(77), net)
        packet = tx.emit(32, 99)
        self.assertEqual(slot.center, tx.listen(32).center)
        self.assertEqual(rx.observe(clock(slot.close_us), slot.center, packet, 32*d.BEAT), (5,34,77))
        self.assertIsNone(rx.confirmed)
        second = rx.plan(clock(slot.close_us))
        follow = tx.emit(33, 99, packet.tag)
        rx.observe(clock(second.close_us), second.center, follow, 33*d.BEAT)
        self.assertEqual(rx.confirmed.site, net.source(77))
        page = public.JoinWindow((5,34,77), 1, 1, 33, public.Admission(), True, True)
        self.assertEqual(rx.admission_candidate(clock(second.close_us), page, boot=99,
                                                generation=1, error_us=5), (5,34,77))
        for bad in (replace(packet, source=81), replace(packet, source=True),
                    replace(packet, source=256), replace(packet, source=78), self.first, None):
            rx = d.Search(net)
            rx.plan(clock(31*d.BEAT))
            self.assertIsNone(rx.observe(clock(slot.close_us), slot.center, bad, 32*d.BEAT))
        for other in (replace(net, key=bytes(32)), replace(net, generation=2),
                      replace(net, network=33), replace(net, lanes=2)):
            rx = d.Search(other)
            attempted = rx.plan(clock(31*d.BEAT))
            self.assertIsNone(rx.observe(clock(slot.close_us), attempted.center, packet, 32*d.BEAT))
        rx = d.Search(net)
        rx.plan(clock(31*d.BEAT))
        rx.observe(clock(slot.close_us), slot.center, packet, 32*d.BEAT)
        rx.plan(clock(slot.close_us))
        rival = d.Tower(net.source(81), net).emit(33, 99, packet.tag)
        rx.observe(clock(second.close_us), second.center, rival, 33*d.BEAT)
        self.assertIsNone(rx.confirmed)
        rx.plan(None)
        self.assertIsNone(rx.capture)

    def test_network_dwell_and_overlap(self):
        import loracell_config as config
        import loracell_twin as twin
        for n in (0, True, 3, 16):
            with self.assertRaises(ValueError):
                d.Network(5, 34, 1, self.site.key, n)
        for n in (1, 2, 4, 8):
            net = d.Network(5, 34, 1, self.site.key, n)
            plans = [d.Tower(net.source(i+1), net).schedule for i in range(n)]
            for beat in range(96):
                self.assertEqual(len(set(p.qk(beat) for p in plans)), n)
                for p in plans:
                    if beat % 32 == 0:
                        self.assertCountEqual(p.block(beat//32), CENTERS)
                    self.assertTrue(set(p.slots(beat)).isdisjoint(p.slots(beat-1)))
        raw, plans = config.book()
        solo, = plans['solo']
        self.assertEqual(d.check_neighborhood([solo]), {(5,34,0):1})
        with self.assertRaises(ValueError):
            d.check_neighborhood([solo, replace(solo, site=5)])
        down = twin.interface_command(twin.desired('solo', raw, [solo]), 'solo','lora0','shutdown')
        self.assertFalse(d.check_neighborhood(twin.compile_plan(down)[1]['solo']))
        with self.assertRaises(ValueError):
            d.private_twin(twin.compile_plan(down)[1]['solo'])
        up = twin.interface_command(down, 'solo','lora0','no shutdown')
        result = d.private_twin(twin.compile_plan(up)[1]['solo'], 1, 16)
        self.assertEqual(result['public_announcements'], 0)
        self.assertEqual(result['search']['confirmed']['by300'], 16)
        rows = list(d.network_study(16))
        self.assertEqual(rows[0]['confirmed']['by300'],16)
        self.assertEqual(rows[-1]['first']['by1800'],0)

    def test_private_config_end_to_end(self):
        import loracell_config as config
        import loracell_config_binary as binary
        import loracell_twin as twin
        raw, plans = config.book()
        first = plans['mixed'][0]
        original = twin.desired('mixed', raw, plans['mixed'])
        ctl = 'discovery private-gnss lanes '
        def profile(count):
            doc = twin.desired('mixed', raw, plans['mixed'])
            for spec in doc['nodes'].values():
                spec['router'].append(ctl+str(count))
            return doc
        with self.assertRaises(ValueError):
            d.private_twin(plans['mixed'])
        for bad in (1, 3, 0, 16):
            with self.assertRaises(ValueError):
                twin.compile_plan(profile(bad))
        for bad in (None, 4):
            partial = profile(2)
            cmds = partial['nodes'][first.name]['router']
            cmds.pop()
            if bad:
                cmds.append(ctl+str(bad))
            with self.assertRaises(ValueError):
                twin.compile_plan(partial)
        configured = profile(2)
        text, sets = twin.compile_plan(configured)
        boards = sets['mixed']
        self.assertEqual(d.private_twin(boards, runs=8)['profile'], 'configured')
        with self.assertRaises(ValueError):
            d.private_twin(boards, 4, 8)
        for b in boards:
            old = binary.unsigned(b.name, twin.render(b.name, original['nodes'][b.name]), 1, 1)
            image = binary.unsigned(b.name, text[b.name], 2, 1)
            self.assertEqual(len(image),len(old)+2)
            self.assertEqual(binary.unpack_verified(image)[0],b)
            self.assertIsNone(public.beacon([b], 1, pressure=2))
            self.assertEqual(public.request(None,'invite',None,1,0),0)
        with self.assertRaises(ValueError):
            public.beacon([first, boards[0]], 0)
        down = twin.interface_command(configured, first.name, 'lora0', 'shutdown')
        self.assertEqual(len(d.private_twin(twin.compile_plan(down)[1]['mixed'], runs=8)
                             ['search']['sites']),1)
        self.assertEqual(twin.interface_command(down, first.name, 'lora0', 'no shutdown'), configured)
        self.assertIsNotNone(public.beacon([first],1))

    def test_replay_study(self):
        rows = list(d.study(16))
        self.assertEqual(rows[0]['n'], 16)
        self.assertEqual(rows[1]['confirmed']['by300'], 16)
        for row in rows[1:]:
            self.assertLessEqual(row['confirmed']['by60'], row['first']['by60'])
            self.assertLess(row['mean_radio_s'], rows[0]['mean_radio_s'])


if __name__ == '__main__':
    unittest.main()
