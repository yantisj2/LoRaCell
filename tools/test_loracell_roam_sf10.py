# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Regression tests for shared appointments and paired mobility scoring."""
from collections import Counter, OrderedDict, defaultdict
from random import Random
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

import loracell_roam_sf10 as sf


def fixture(plan):
    m = object.__new__(sf.Fallback)
    m.sf10_plan = sf.PLANS[plan]
    m.sf10_counts = Counter()
    m.tick = 11
    m.a = SimpleNamespace(control_loss=0)
    m.cue_noise = Random(0)
    m.forced = set()
    m.radio = SimpleNamespace(no_timing={7:11}, last={7:11}, noise=Random(1),
                              pass_rf=Mock(return_value=True))
    m.tx = Mock()
    return m


class TestCue(TestCase):
    def test_slot_boundaries(self):
        required = sf.CUE+2*sf.MAX_FRAME+3*sf.GUARD
        self.assertEqual(required, 718224)
        self.assertTrue(sf.fits(724640, 2))
        self.assertTrue(sf.fits(required, 2))
        self.assertFalse(sf.fits(required-1, 2))
        self.assertFalse(sf.fits(724640, 3))
        self.assertEqual(max(sf.CUE, sf.MAX_FRAME), 233984)

    def test_no_tx_on_untimed_repeat_or_forced_outage(self):
        m = fixture("grant")
        self.assertFalse(m.decode_sf10(7))
        m.sf10_plan = sf.PLANS["sync"]
        m.forced.add(7)
        self.assertFalse(m.decode_sf10(7))
        m.radio.pass_rf.assert_not_called()

    def test_heard_timestamp_is_scoped(self):
        m = fixture("sync")
        old = m.radio.noise
        self.assertTrue(m.decode_sf10(7))
        self.assertIs(m.radio.noise, old)
        self.assertEqual(m.radio.no_timing[7], m.tick)
        self.assertEqual(m.sf10_counts["cue_reclock"], 1)
        m.radio.pass_rf.return_value = False
        self.assertFalse(m.decode_sf10(7))
        self.assertEqual(m.sf10_counts["cue_failed"], 1)
        m.radio.pass_rf.assert_called_with(7, 10, False)

    def test_repeat_charged_without_a_recovery(self):
        m = fixture("share")
        m.beacon(4)
        m.tx.assert_called_once_with(4, sf.CUE, "mgmt")
        self.assertEqual(m.sf10_counts["cue_us"], sf.CUE)
        self.assertFalse(m.sf10_counts["cue_ok"])

    def test_shared_turn_requires_existing_reservation(self):
        m = fixture("share")
        m.contact = {}
        m.sf10_wave = Counter()
        m.handoff_wave = Mock()
        m.active_recovery = Mock()
        m.wave(8, 0, 1, 724640, Counter())
        m.active_recovery.assert_not_called()
        m.handoff_wave.assert_called_once()

    def test_one_cell_rotates_without_double_booking(self):
        m = fixture("share")
        m.contact = {8:object()}
        m.home = {7:8, 9:8, 10:8}
        m.cover = {7, 9, 10}
        m.moving = {10:True}
        m.sf10_wave, m.last_rescue, m.log_roam = Counter(), Counter(), Counter()
        m.handoff_wave, m.active_recovery = Mock(), Mock()
        for tick in (11, 11, 12):
            m.tick = tick
            m.wave(8, tick*sf.B, 1, 724640, Counter())
        self.assertEqual([x.args[1] for x in m.active_recovery.call_args_list], [7, 9])
        self.assertEqual(m.handoff_wave.call_args_list[0].args[3], 724640-sf.MAX_FRAME-sf.GUARD)
        self.assertEqual(m.active_recovery.call_args_list[0].args[-1], 11*sf.B+724640-sf.MAX_FRAME-sf.GUARD)

    def test_real_downlink_required_even_when_cue_lost(self):
        m = fixture("share")
        m.check, m.block, m.offline = {7}, set(), set()
        m.forced.add(7)
        p = sf.op.t.b.Post(0, 8, "routed", {9:(7,)}, 1, 100*sf.S)
        m.pending_sf10 = {7:OrderedDict([(p, 1)])}
        m.sf10_downlink = Mock()
        m.active_recovery(9, 7, sf.S, 2*sf.S)
        m.tx.assert_called_once_with(9, sf.rf(10, 64), "down")
        m.sf10_downlink.assert_not_called()
        self.assertFalse(p.heard)

    def test_no_free_receipt_or_leaked_return_slot(self):
        m = fixture("share")
        m.position, m.returns = 3, defaultdict(dict)
        prior = m.returns
        p = sf.op.t.b.Post(0, 8, "routed", {9:(7,)}, 1, 100*sf.S)
        receipt = sf.op.t.b.Post(0, 7, "routed", {8:(8,)}, 2, 100*sf.S)
        m.originals = {receipt:p}
        def decode(*args):
            p.heard.add(7)
            m.returns["SR",0][9] = receipt
        m.receive_down, m.retry_receipt = decode, Mock()
        m.sf10_downlink(p, 9, 7, sf.S)
        self.assertIs(m.returns, prior)
        self.assertEqual(m.position, 3)
        m.retry_receipt.assert_called_once_with(receipt)
        self.assertFalse(receipt.heard)

    def test_uplink_can_promote_normal_listener_without_leaking_timing(self):
        m = fixture("share")
        m.check, m.block, m.offline = {7}, set(), set()
        m.heard, m.seen = {7:False}, {7:11}
        m.listen, m.online = set(), set()
        m.primary, m.fallback, m.sent = set(), set(), set()
        m.pending_sf10 = {7:OrderedDict()}
        m.source = {7:[sf.op.t.b.Post(0, 7, "routed", {8:(8,)}, 1, 100*sf.S)]}
        m.stats, m.clean = Counter(), Mock(return_value=True)
        def uplink(u, *args, **kw):
            self.assertTrue(m.heard[u] and u in m.online)
            self.assertNotIn(u, m.listen)
            m.listen.add(u)
            m.stats["client_us"] += sf.rf(10, 64)
            m.source[u].pop()
        m.upload = uplink
        m.active_recovery(9, 7, sf.S, 2*sf.S)
        self.assertIn(7, m.listen)
        self.assertNotIn(7, m.online)
        self.assertFalse(m.heard[7])
        self.assertEqual(m.sf10_counts["rescue_up_ok"], 1)

    def target(self, plan, state):
        m = fixture(plan)
        m.a.control_loss = 0
        m.setup_rng = Random(5)
        m.home = {7:5}
        m.contact = {8:SimpleNamespace(u=7, old=5, due=0, state=state)}
        m.log_roam = Counter()
        m.names = {7:sf.op.ir.Client(sf.op.DOMAINS[sf.a.PARENT[8]], 17)}
        m.contact_step = Mock()
        return m

    def test_fixed_sf_is_known_before_normal_grant(self):
        for heard in (False, True):
            m = self.target("fixed", "request")
            m.radio.can_schedule = Mock(return_value=heard)
            m.handoff_wave(8, sf.S, 1, 724640, Counter())
            self.assertEqual(m.contact_step.call_args.args[-1], 10)
            self.assertEqual(m.sf10_counts["cue_reclock"], int(not heard))
            self.assertEqual(m.log_roam["reserved_us"], 724640)

    def test_blind_activation_is_billed_and_never_activates(self):
        m = self.target("clocked", "activate")
        m.radio.can_schedule = Mock(return_value=False)
        m.handoff_wave(8, sf.S, 1, 724640, Counter())
        m.contact_step.assert_not_called()
        self.assertEqual(m.sf10_counts["blind_tx"], 1)
        self.assertEqual(m.log_roam["missed"], 1)
        self.assertEqual(m.log_roam["access_tower_us"], sf.rf(10,64))
        self.assertEqual([call.args[1] for call in m.tx.call_args_list], [sf.CUE, sf.rf(10,64)])

    def test_client_does_not_send_on_unheard_assignment(self):
        m = self.target("fixed", "request")
        m.radio.can_schedule = Mock(return_value=False)
        m.radio.pass_rf.return_value = False
        m.handoff_wave(8, sf.S, 1, 724640, Counter())
        m.contact_step.assert_not_called()
        self.assertEqual(m.log_roam["access_tx"], 0)
        self.assertEqual(m.log_roam["missed"], 1)
        m.tx.assert_called_once_with(8, sf.CUE, "mgmt")


class TestScoring(TestCase):
    def test_only_complete_pairs_are_reported(self):
        import loracell_roam_sf10_report as report
        self.assertEqual(len(set(report.expected())), 22)
        with self.assertRaises(AssertionError):
            report.read([])

    def test_unfinished_visits_remain_charged(self):
        import loracell_roam_sf10_report as report
        r = Counter(weak=24, weak_moves=120, weak_beats=1440, guest_planned=576,
                    scheduled=2880, finished=2780, before_next=2780, departed=99, roam_open=1)
        report.validate(r, "fixed", 120)
        r["roam_open"] = 0
        with self.assertRaises(AssertionError):
            report.validate(r, "fixed", 120)

    def test_cannot_credit_a_timestamp_in_clocked_plan(self):
        import loracell_roam_sf10_report as report
        r = Counter(weak=24, weak_moves=120, weak_beats=1440, guest_planned=576,
                    scheduled=2880, finished=2880, before_next=2880, target_turns=1,
                    reserved_us=724640, cues=1, cue_us=sf.CUE, cue_tries=1, cue_ok=1, cue_reclock=1)
        report.validate(r, "fixed", 120)
        with self.assertRaises(AssertionError):
            report.validate(r, "clocked", 120)
