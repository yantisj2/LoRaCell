#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original data CC BY 4.0.
"""One shared SF10 rendezvous in an existing SR wave. Fixed-departure packet trials."""
import argparse
from collections import Counter, OrderedDict, defaultdict
import csv
from dataclasses import dataclass
from fractions import Fraction
from multiprocessing import Pool
from pathlib import Path
from random import Random
from unittest.mock import patch

import loracell_roam_proof as rp

op, a, B, S = rp.op, rp.a, rp.B, rp.S
rf = op.t.tr.rf
GUARD = 30_000
CUE = rf(10, 40)
MAX_FRAME = rf(10, 72)
PRIMARY = tuple(op.SEEDS)
FRESH = tuple(range(81500, 81516))
HOLDOUT = tuple(range(82600, 82616))
SEEDS = PRIMARY + FRESH + HOLDOUT


@dataclass(frozen=True)
class Plan:
    repeat: bool = False
    timestamp: bool = False
    active: int = 0
    fixed: bool = False


PLANS = {"base": Plan(), "grant": Plan(True), "sync": Plan(True, True),
         "locked": Plan(True, False, 1), "share": Plan(True, True, 1), "third": Plan(True, True, 2),
         "clocked": Plan(True, False, 1, True), "fixed": Plan(True, True, 1, True)}
EXTRA = ("weak180 weak_moves weak_activated weak_onair weak_beats never_confirmed "
         "target_turns gate_miss lost_clock forced_block cues cue_us cue_tries cue_ok "
         "cue_timed cue_reclock cue_failed extra_waves active_turns active_ok active_us "
         "rescue_up rescue_down rescue_up_ok rescue_down_ok blind_tx").split()


def fits(width, n):
    return (0 <= n <= 2 and CUE <= 400000 and MAX_FRAME <= 400000
            and CUE+GUARD+n*(MAX_FRAME+GUARD) <= width)


class Fallback(rp.Trial):
    sf10_plan = PLANS["base"]
    name_sf10 = "base"

    def install(self):
        super().install()
        self.cover = set()
        self.last_rescue = Counter()
        self.sf10_wave = Counter()
        self.pending_sf10 = {u:OrderedDict() for u in self.guests}
        self.cue_noise = Random(self.a.seed+83000)
        self.sf10_counts = Counter()
        self.weak_visitors = {u for u in self.guests if self.radio.tier[u] == "weak"}
        self.sf10_counts["weak_moves"] = sum(u in self.weak_visitors for v in self.move_plan.values() for u in v)

    def prepare(self, beat):
        super().prepare(beat)
        self.sf10_counts["weak_beats"] += len(self.weak_visitors)
        self.sf10_counts["weak_onair"] += len(self.weak_visitors-self.offline-self.block)

    def switch(self, m, now):
        self.sf10_counts["weak_activated"] += m.u in self.weak_visitors
        self.pending_sf10[m.u].clear()
        self.cover.discard(m.u)
        if getattr(m, "long_access", False):
            self.cover.add(m.u)
        super().switch(m, now)

    def beacon(self, i):
        # One 40 B authenticated recovery assignment, charged even if nobody
        # needs the repeat. Its channel/time follow the prearranged hop plan.
        self.tx(i, CUE, "mgmt")
        self.sf10_counts["cues"] += 1
        self.sf10_counts["cue_us"] += CUE

    def decode_sf10(self, u):
        if u in self.forced:
            return False
        timed = self.radio.no_timing[u] != self.tick
        if not timed and not self.sf10_plan.timestamp:
            return False
        self.sf10_counts["cue_tries"] += 1
        # Retain the same propagation, slow shadow and loss model. A new
        # hopped transmission has its own fast noise and packet loss draws.
        old = self.radio.noise
        self.radio.noise = self.cue_noise
        try:
            ok = (self.cue_noise.random() >= self.a.control_loss
                  and self.radio.pass_rf(u, 10, False))
        finally:
            self.radio.noise = old
        self.sf10_counts["cue_ok" if ok else "cue_failed"] += 1
        if ok:
            self.sf10_counts["cue_timed" if timed else "cue_reclock"] += 1
        return ok

    def last_hop(self, obj, u, site, now):
        first = site == self.home[u] and obj.serial not in self.at_site[u]
        super().last_hop(obj, u, site, now)
        if self.sf10_plan.active and first and u in self.cover and now < obj.expires:
            q = self.pending_sf10[u]
            if len(q) == 4:
                q.popitem(last=False)
            q[obj] = now

    def route(self, p, site, targets, now):
        if self.sf10_plan.active and p.sender in self.pending_sf10 and p in self.originals:
            self.pending_sf10[p.sender].pop(self.originals[p], None)
        return super().route(p, site, targets, now)

    def contact_step(self, move, site, now, width, address_size, sf):
        if ((sf == 10 and not self.sf10_plan.fixed) or
                self.radio.estimate[move.u] < 6 or now-move.start >= 5*B):
            move.long_access = True
        return super().contact_step(move, site, now, width, address_size, sf)

    def extra_copy(self, d):
        if getattr(d, "sf10_replay", False):
            return True  # This extra transmission cannot open another copy train.
        return super().extra_copy(d)

    def wave(self, i, now, n, width, occupied):
        # A rescue assignment is chosen before learning whether this beat's
        # normal grant arrived. No knowledge of the terminal FIFO is required.
        m = self.contact.get(i)
        if (not self.sf10_plan.active or self.sf10_wave[i] == self.tick or
                (not m and (self.sf10_plan.active == 1 or (i+self.tick)%3))):
            return self.handoff_wave(i, now, n, width, occupied)
        eligible = [u for u in self.cover if self.home[u] == i and u not in self.moving]
        if not eligible:
            return self.handoff_wave(i, now, n, width, occupied)
        u = min(eligible, key=lambda v:(self.last_rescue[v], v))
        self.last_rescue[u] = self.tick
        self.sf10_wave[i] = self.tick
        assert fits(width, 1+bool(m)) and n == 1
        if m:
            self.log_roam["reserved_us"] += MAX_FRAME+GUARD
            self.handoff_wave(i, now, n, width-(MAX_FRAME+GUARD), occupied)
        else:
            self.beacon(i)
            self.log_roam["reserved_us"] += width
            self.sf10_counts["extra_waves"] += 1
        # The final opportunity has a distinct scheduled hop. Budget the
        # longest possible frame even when the terminal remains silent.
        self.active_recovery(i, u, now, now+width-(MAX_FRAME+GUARD))

    def active_recovery(self, i, u, start, now):
        c = self.sf10_counts
        c["active_turns"] += 1
        assert u not in self.offline and u not in self.block
        q = self.pending_sf10[u]
        for obj, stamp in list(q.items()):
            if now >= min(stamp+120*S, obj.expires):
                del q[obj]
        p = next((obj for obj,stamp in q.items() if stamp <= start), None)
        listening = u in self.check and u not in self.forced
        if listening and self.radio.last[u] != self.tick:
            self.hears(u)
        ok = listening and self.decode_sf10(u)
        c["active_ok"] += ok
        if p is not None:
            del q[p]
            cost = rf(10, 64)
            self.tx(i, cost, "down")
            c["active_us"] += cost
            c["rescue_down"] += 1
            if not ok or now+cost >= p.expires:
                return
        elif not (ok and self.clean(u) and u not in self.sent and u not in self.primary
                  and u not in self.fallback and self.source[u]
                  and self.source[u][0].born <= now < self.source[u][0].expires):
            return
        # Scoped grant only. No authorization or timing leaks to other slots.
        saved = self.heard[u], self.seen[u], u in self.online, u in self.listen
        self.heard[u], self.seen[u] = True, self.tick
        self.online.add(u)
        # Only the downlink borrows a one-slot listen. Successful ordinary
        # uploads must keep the normal promotion created by accept_posts().
        if p is not None:
            self.listen.add(u)
        try:
            if p is not None:
                self.sf10_downlink(p, i, u, now+cost)
            else:
                before = self.stats["client_us"]
                first = self.source[u][0]
                self.upload(u, now, MAX_FRAME+GUARD, express_sf=10)
                elapsed = self.stats["client_us"]-before
                assert 0 <= elapsed <= MAX_FRAME
                c["active_us"] += elapsed
                c["rescue_up"] += elapsed > 0
                c["rescue_up_ok"] += first not in self.source[u]
        finally:
            self.heard[u], self.seen[u] = saved[:2]
            if not saved[2]:
                self.online.discard(u)
            if p is not None and not saved[3]:
                self.listen.discard(u)

    def sf10_downlink(self, p, site, u, when):
        assert p.targets == {site:(u,)}
        d = op.t.b.Delivery(p, site)
        d.reopened = d.sf10_replay = True
        before = u in p.heard
        # The appointment has no paired return. Put any newly generated
        # recipient proof in the ordinary FIFO, paying for a later uplink.
        saved = self.position, self.returns
        self.position, self.returns = 0, defaultdict(dict)
        try:
            self.receive_down(d, 1, when, -1001, 10, False, {})
            for batch in self.returns.values():
                for ack in batch.values():
                    assert self.originals[ack] is p and ack.sender == u
                    self.retry_receipt(ack)
        finally:
            self.position, self.returns = saved
        self.sf10_counts["rescue_down_ok"] += not before and u in p.heard

    def handoff_wave(self, i, now, n, width, occupied):
        m = self.contact.pop(i, None)
        if m is None:
            return super().wave(i, now, n, width, occupied)
        u = m.u
        assert n == 1 and self.home[u] == m.old and m.due <= now
        c = self.sf10_counts
        c["target_turns"] += 1
        self.log_roam["reserved_us"] += width
        if self.sf10_plan.repeat:
            assert fits(width, 1)
            self.beacon(i)
            now += CUE+GUARD
            width -= CUE+GUARD
        # Same short-circuit draw order as Operator.wave. If a control
        # packet was erased before a timing check, require current clock
        # evidence or a timestamped rescue.
        erased = self.setup_rng.random() < self.a.control_loss
        ok = not erased and self.radio.can_schedule(u) and u not in self.forced
        if not ok:
            c["gate_miss"] += 1
            c["forced_block"] += u in self.forced
            c["lost_clock"] += self.radio.no_timing[u] == self.tick
            if erased and self.sf10_plan.repeat and self.radio.last[u] != self.tick:
                self.radio.can_schedule(u)
            if not self.sf10_plan.repeat or not self.decode_sf10(u):
                # A tower cannot infer a missed cue. In the fixed plan,
                # it transmits its scheduled downlink even on a deaf visit.
                if self.sf10_plan.fixed and m.state in ("offer", "activate"):
                    cost = rf(10, 64)
                    assert cost+GUARD <= width
                    self.tx(i, cost, "mgmt")
                    self.log_roam["access_tower_us"] += cost
                    self.log_roam["access_tx"] += 1
                    c["blind_tx"] += 1
                self.log_roam["missed"] += 1
                return
        kind, raw = op.ir.encode(self.names[u], op.DOMAINS[a.PARENT[i]])
        assert op.ir.decode(kind, raw, op.DOMAINS[a.PARENT[i]]) == self.names[u]
        # A single receiver needs a known SF before the slot starts.
        # Earlier arms retain the grant-dependent choice as a sensitivity.
        sf = 10 if self.sf10_plan.fixed or not ok else 8
        self.contact_step(m, i, now, width, len(raw), sf)


def score(m, case, seed):
    row = rp.score(m, case, seed)
    c = m.sf10_counts
    proof = Counter()
    for posts in m.pairings:
        start = posts[0].born
        if not op.START <= start < op.END:
            continue
        u = op.visitor(posts[0], m.guests)
        if u not in m.weak_visitors:
            continue
        for p in posts:
            ack = m.receipts.get(p)
            if ack and m.done.get(ack.serial, start+rp.H) < start+rp.H:
                proof[u] += 1
                c["weak180"] += m.done[ack.serial]-p.born <= 180*S
    assert sum(proof.values()) == row["weak_proved"]
    c["never_confirmed"] = len(m.weak_visitors-proof.keys())
    assert c["cue_ok"]+c["cue_failed"] == c["cue_tries"]
    assert c["cue_timed"]+c["cue_reclock"] == c["cue_ok"]
    assert c["cue_us"] == c["cues"]*CUE
    assert c["weak_activated"] <= c["weak_moves"]
    assert row["weak"] == 24*len(m.weak_visitors)
    row.update({k:c[k] for k in EXTRA})
    row["dwell"] = int(m.scenario.interval*60)
    row["policy"] = m.name_sf10
    return row


def simulate(job):
    beats, name, seed = job
    # Fraction keeps exact phase generation and the prior work's setup clock.
    profile = (Fraction(beats, 6), min(12, beats), "healthy", "ten")
    with (patch.dict(a.PROFILES, {"sweep":profile}),
          patch.object(a, "RegionalLedger", rp.Ledger), patch.object(a, "Region", Fallback),
          patch.object(a, "score", score), patch.object(Fallback, "handoff_plan", rp.POLICIES["rotate"]),
          patch.object(Fallback, "roam_trial", "rotate"), patch.object(Fallback, "name_sf10", name),
          patch.object(Fallback, "sf10_plan", PLANS[name])):
        return a.simulate(("sweep", "home", seed))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--plans", choices=PLANS, nargs="+", default=list(PLANS))
    p.add_argument("--beats", type=int, nargs="+", default=[12])
    p.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    p.add_argument("--workers", type=int, default=1)
    args = p.parse_args()
    if (not __debug__ or args.workers < 1 or any(t < 1 or 1440%t for t in args.beats)
            or any(len(g)!=len(set(g)) for g in (args.seeds, args.plans, args.beats))):
        p.error("Enable assertions. Use distinct cases and positive dwell times dividing 1440 beats.")
    jobs = [(b, name, seed) for seed in args.seeds for b in args.beats for name in args.plans]
    trace = {}
    with args.output.open("x", newline="") as out, Pool(args.workers, maxtasksperchild=4) as pool:
        for i, r in enumerate(pool.imap(simulate, jobs)):
            match = tuple(r[k] for k in ("resident_trace", "guest_trace", "resident_planned",
                                          "guest_planned", "listeners", "samples", "alarms", "weak"))
            assert trace.setdefault(r["seed"], match) == match
            if not i:
                writer = csv.DictWriter(out, fieldnames=r)
                writer.writeheader()
            writer.writerow(r)
            out.flush()


if __name__ == "__main__":
    main()
