# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation results CC BY 4.0.
"""Offline endpoint and path checks. Run with -B and assertions enabled.

Discovery exercises short compiled runs. See --audit for four-hour diagnostics.
Import simulator modules lazily so staged qk_beats and qk_star can load first.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


class Witness:
    """Track object identity independently of the simulator's serial-keyed scores."""

    def __init__(self, m, fault=None):
        self.m, self.fault = m, fault
        self.peers = {}
        self.sent = {}
        self.at = {}
        self.decoded = {}
        self.proof = {}
        self.original = {}
        self.previous = {}
        self.count = Counter()
        self.first_conflict = None
        self.unticketed = set()

    def capture(self, a):
        self.region = a
        self.dialogues = []
        for group in a.allgroups:
            left, right = group[0].sender, group[1].sender
            if left not in a.new or right not in a.new:
                continue
            assert len(group) == 6 and left != right
            turns = tuple(group)
            gaps = tuple(a.replies[p][1] for p in turns[:-1])
            self.dialogues.append((turns[0].born, turns, gaps))
            for p in turns:
                assert p not in self.peers and p.sender == left
                assert p.targets == {a.home[right]: (right,)}
                self.peers[p] = left, right
                left, right = right, left

    def register(self, p, current):
        a = self.region
        if a.originals.get(p) in self.peers:
            assert current is not None
            data, end = current
            assert a.originals[p] is data and data not in self.proof
            src, dst = self.peers[data]
            assert data.heard == {dst} and p.sender == dst
            assert p.targets == {a.home[src]: (src,)}
            assert p.born == end + 30000 and p.expires == data.expires
            self.proof[data] = p
            self.original[p] = data
            self.peers[p] = dst, src
        if p in self.peers:
            assert p not in self.sent and p.sender == self.peers[p][0]
            self.sent[p] = p.born

    def hop(self, item, edge, start, cutoff, end):
        ready, kind, _, _, p = item
        if isinstance(p, self.m.op.r.Leg):
            p = p.body
        if p not in self.peers:
            return
        src, dst = edge
        assert self.at[p, src] <= ready <= cutoff <= start < end
        cut = self.m.op.r.OUT
        assert not ({src, dst} == {0, 3} and cut <= start < cut + 900*self.m.S)
        assert kind == (self.m.t.tr.RECEIPT if p in self.original else self.m.t.tr.DATA)
        self.at[p, dst] = min(end, self.at.get((p, dst), end))
        self.count['hops'] += 1
        if self.fault == 'trunk':
            self.count['rejected'] += 1
            return True

    def attempt(self, d, end, channel):
        a, p = self.region, d.post
        _, dst = self.peers[p]
        assert d.site == a.home[dst] and p.targets == {d.site: (dst,)}
        assert self.at[p, d.site] == p.at_cell < end
        prior = self.previous.get(p)
        self.previous[p] = (a.tick, channel)
        if not getattr(d, 'bonus', False):
            return False
        assert p in self.original and prior is not None
        self.count['bonus'] += 1
        self.count['same_beat'] += prior[0] == a.tick
        if prior[1] != channel:
            return False
        self.count['same_center'] += 1
        if not self.first_conflict:
            self.first_conflict = dict(serial=p.serial, site=d.site, previous=prior[0],
                                       tick=a.tick, center=channel)
        return True

    def check(self, row=None):
        a, m = self.region, self.m
        assert len(a.cells) == 24 and len(a.router.routes) == 48
        assert self.dialogues and len(self.dialogues) == len(a.groups)
        assert all(isinstance(q, m.r2.Link) for q in a.router.routes.values())
        serials = set()
        for p, born in self.sent.items():
            assert p.serial > 0 and p.serial not in serials
            serials.add(p.serial)
            assert a.done.get(p.serial) == self.decoded.get(p), ('decode', p.serial)
            assert p.born == born
            if p in self.original:
                assert a.originals[p] is self.original[p]
            else:
                assert a.receipts.get(p) is self.proof.get(p)
                assert (p in self.proof) == (p in self.decoded)
        c = Counter()
        cut = m.op.r.OUT
        heal = cut + 900*m.S
        for opened, turns, gaps in self.dialogues:
            assert turns[0].born == opened
            close = opened + m.H
            for j, p in enumerate(turns):
                if p in self.sent and j:
                    assert self.sent[p] == self.decoded[turns[j-1]] + gaps[j-1]
                    self.count['replies'] += 1
                if not m.START <= opened < m.END:
                    continue
                sent = self.sent.get(p, close) < close
                rx = self.decoded.get(p, close)
                ack = self.decoded.get(self.proof.get(p), close)
                assert ack >= close or (sent and rx < ack)
                c['native_offered'] += 1
                c['native_submitted'] += sent
                c['native_arrived'] += rx < close
                c['native_fast'] += rx < close and rx - p.born <= m.B
                c['native_minute'] += rx < close and rx - p.born <= 60*m.S
                c['native_verified'] += ack < close
                if cut <= opened < heal:
                    c['cut_planned'] += 1
                    c['cut_verified'] += ack < close
                    c['cut_proof180'] += ack < close and ack - p.born <= 180*m.S
                if sent and cut <= p.born < heal:
                    c['sent_n'] += 1
                    c['sent_proof'] += ack < close
                    c['sent_live'] += ack < heal and ack < close
        if row is not None:
            assert c['native_offered'] and c['cut_planned'] and c['sent_n']
            for k, value in c.items():
                if k.startswith('sent_') and 'sent_n' not in row:
                    continue
                assert row[k] == value, (k, row[k], value)
            if 'bonus_count' in row:
                assert row['bonus_count'] == self.count['bonus']
                assert row['bonus_new'] == self.count['bonus_decodes']
        return dict(c)


def instrument(w, region, controller):
    """Observe successful access, actual hop deliveries and endpoint decodes."""
    class Region(region):
        current = None

        def install(self):
            super().install()
            w.capture(self)

        def arrive(self, p):
            w.register(p, self.current)
            return super().arrive(p)

        def accept_posts(self, u, posts, leased, now, width):
            for p in posts:
                if p in w.peers:
                    assert w.sent[p] <= now and u == w.peers[p][0]
                    w.at.setdefault((p, self.home[u]), now + width)
            return super().accept_posts(u, posts, leased, now, width)

        def receive_down(self, d, pri, now, center, sf, bad, outcomes):
            p = d.post
            if p not in w.peers:
                origin = self.originals.get(p)
                before = bool(p.heard)
                super().receive_down(d, pri, now, center, sf, bad, outcomes)
                if origin in w.unticketed and origin in self.scored and p.heard and not before:
                    w.count['unticketed_scored_outbound_decodes'] += 1
                return
            conflict = w.attempt(d, now, center)
            proof = p in w.original
            kind = 'proof' if proof else 'data'
            if w.fault == kind:
                # Reject this record at the receiver, including every retry.
                bad = True
                w.count['rejected'] += 1
            self.current = (p, now)
            super().receive_down(d, pri, now, center, sf, bad, outcomes)
            self.current = None
            if p.heard and p not in w.decoded:
                dst = w.peers[p][1]
                assert p.heard == {dst} and not bad and outcomes[dst]
                assert w.sent[p] < now < p.expires
                w.decoded[p] = now
                w.count[kind + '_decodes'] += 1
                if getattr(d, 'bonus', False):
                    w.count['bonus_decodes'] += 1
                    w.count['same_center_decodes'] += conflict

    class Controller(controller):
        def send(self, i, radio, up, now, width, sf, ends=None):
            self.trace_turn = (now, now - 40000*ends[0][1])
            return super().send(i, radio, up, now, width, sf, ends)

        def deliver(self, item, up, i, now):
            edge = self.edges[i] if up else self.edges[i][::-1]
            if w.hop(item, edge, *self.trace_turn, now):
                # Lose the application record after successful hop custody.
                return
            return super().deliver(item, up, i, now)

    return Region, Controller


def trial(m, path, seed, share=100, beats=None, fault=None, bench=None, policy=None):
    w = Witness(m, fault)
    original = m.run
    run_model = m.op.shared.run_model

    class Air(m.Air):
        def hear_ack(self, y, p):
            if (y == 0 and p in self.m.requested and p not in self.acked
                    and self.now < p.born + 180*m.S):
                # Inspect the gateway's actual live ticket table before consumption.
                ident = (p.sender, self.m.idx[p], m.destination(p))
                if not any(until*m.S > self.now and tuple(key) == ident
                           for until, *key in self.gateway.pending.values()):
                    w.count['unticketed_' + self.m.kind[p]] += 1
                    w.unticketed.add(p)
            super().hear_ack(y, p)

    def watched(job):
        region, router = instrument(w, m.Region, m.Controller)
        with (patch.object(m, 'Region', region), patch.object(m, 'Controller', router),
              patch.object(m, 'Air', Air)):
            if not beats:
                return original(job)
            with (patch.object(m.op.shared, 'run_model',
                               lambda *args: run_model(*args, beats=beats)),
                  patch.object(m, 'measure', lambda *_: {})):
                return original(job)

    with patch.object(m, 'run', watched):
        if bench:
            row = bench.run((policy, seed, share, path))
        else:
            row = m.run((seed, 'plus', share, 'shared', path))
    scores = w.check(None if beats else row)
    return w, scores


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import loracell_transition as m
        if not __debug__:
            raise RuntimeError("Assertions are required")
        cls.m = m
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.lib = m.r2.build(tmp.name)

    def test_native_and_mutated_score(self):
        w, _ = trial(self.m, self.lib, 61305, beats=36)
        self.assertGreater(w.count['hops'], 0)
        self.assertGreater(w.count['proof_decodes'], 0)
        self.assertGreater(w.count['replies'], 0)
        # Keep aggregate totals unchanged. A wrong timestamp must still fail.
        p = next(p for p in w.decoded if p in w.original)
        w.region.done[p.serial] += 1
        with self.assertRaisesRegex(AssertionError, 'decode'):
            w.check()

    def test_no_delivery_stops_replies(self):
        w, _ = trial(self.m, self.lib, 61305, beats=36, fault='data')
        self.assertGreater(w.count['rejected'], 0)
        self.assertFalse(w.proof)
        self.assertEqual(w.count['replies'], 0)

    def test_lost_forwarding_after_custody_preserves_local_service(self):
        w, _ = trial(self.m, self.lib, 61305, beats=36, fault='trunk')
        self.assertGreater(w.count['rejected'], 0)
        self.assertGreater(w.count['proof_decodes'], 0)
        for p in w.decoded:
            u, v = w.peers[p]
            self.assertEqual(w.region.home[u], w.region.home[v])

    def test_no_return_proof_preserves_data_and_replies(self):
        w, _ = trial(self.m, self.lib, 61305, beats=36, fault='proof')
        self.assertGreater(w.count['rejected'], 0)
        self.assertGreater(w.count['replies'], 0)
        self.assertGreater(w.count['data_decodes'], 0)
        self.assertEqual(w.count['proof_decodes'], 0)


def egress(m, occupied):
    """Simulate one gateway RF exchange and observe downstream site bus requests."""
    now = m.FIRST
    p = m.t.b.Post(now, 4, 'routed', {0: (7,)}, 1, now + m.H)
    model = SimpleNamespace(conversion=(50, 'shared'), a=SimpleNamespace(seed=61305),
                            names={4: m.op.ir.Client(m.op.DOMAINS[1], 77)},
                            kind={p: m.OUT}, idx={p: 998}, requested={p}, originals={},
                            counters=Counter(), got={}, replies={}, bus=Mock(),
                            make_status=Mock(), bridge_count=Mock())
    edge = m.Air(model, 0, [7], 'us')
    for k in range(occupied):
        edge.gateway.admit(now/m.S, ('fill', k), (4, k, 7))
    assert len(edge.gateway.pending) == occupied
    edge.down(p)
    edge.advance(now + 5*m.S)
    return sum(call.args[-1] is model.make_status for call in model.bus.call_args_list)


def audit():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--audit', choices=['native', 'mixed', 'capacity', 'guard', 'lean'], required=True)
    cli.add_argument('--seed', type=int, default=61305)
    cli.add_argument('--overlay', type=Path,
                     default=Path('artifacts/local/receipt-downlinks'))
    args = cli.parse_args()
    if not __debug__:
        cli.error("Assertions are required")
    with tempfile.TemporaryDirectory() as tmp:
        bench = None
        if args.audit in ('lean', 'guard'):
            tools = Path(__file__).resolve().parent
            for script in ('study', 'experiment', 'access', 'bench', 'make_link', 'make_access'):
                shutil.copy(args.overlay / (script + '.py'), tmp)
            for script in ('make_link.py', 'make_access.py'):
                subprocess.run([sys.executable, '-B', script, str(tools)], cwd=tmp, check=True)
            sys.path.insert(0, tmp)
            import bench
        import loracell_transition as m
        if args.audit == 'capacity':
            counts = {n: egress(m, n) for n in (0, 63, 64)}
            print(json.dumps(dict(status_handoffs_by_occupied_slots=counts)))
            return int(counts != {0: 1, 63: 1, 64: 0})
        w, scores = trial(m, m.r2.build(tmp), args.seed, 50 if args.audit == 'mixed' else 100,
                          bench=bench, policy=args.audit)
        report = dict(policy=args.audit, seed=args.seed, scores=scores,
                      events=dict(w.count), first_conflict=w.first_conflict)
        print(json.dumps(report, sort_keys=True))
        return int(bool(w.first_conflict or w.unticketed))


if __name__ == '__main__':
    if '--audit' in sys.argv:
        sys.exit(audit())
    unittest.main()
