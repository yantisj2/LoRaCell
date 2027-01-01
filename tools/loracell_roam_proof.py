#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original data CC BY 4.0.
"""Roaming DM receipts and target-bound authorization on the 24-site operator ring."""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass, replace
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_anchor as a

op, B, S, H = a.op, a.B, a.S, a.op.H
BASE_SCORE = a.score
PROFILES = {"two": "busy", "three": "busy3", "five": "busy5", "one": "busy1"}


@dataclass(frozen=True)
class Policy:
    proof: bool = False
    fast: bool = False
    strict: bool = False
    robust: bool = False
    selective: bool = False
    cold: bool = False
    rotate: bool = False


MOBILE = Policy(proof=True, fast=True, strict=True)
MARGIN = replace(MOBILE, robust=True)
SELECT = replace(MARGIN, selective=True)
POLICIES = {
    "base": Policy(), "journal": Policy(proof=True), "fast": Policy(fast=True),
    "both": Policy(proof=True, fast=True),
    "travel": Policy(strict=True), "carry": Policy(strict=True, proof=True),
    "quick": Policy(strict=True, fast=True), "mobile": MOBILE, "margin": MARGIN,
    "select": SELECT, "cold": replace(SELECT, cold=True),
    "rotate": replace(SELECT, rotate=True),
}
FIELDS = ("outgoing incoming out_proved in_proved blocked dm_source dm_link dm_down "
          "to_guest_source to_guest_link to_guest_down to_home_source to_home_link to_home_down "
          "weak weak_proved g60 pending_ids extra_proofs revisits evictions fast_requests departed unavailable opportunities long_rf missing_context filtered_copy").split()


class Ledger(a.RegionalLedger):
    def forward(self, site, now, kind, expiry, targets, body):
        if self.m.handoff_plan.proof and site == a.HOME and kind == op.t.tr.RECEIPT and len(targets) == 1:
            u = op.visitor(body, self.m.guests)
            if u is not None and body.sender != u:
                self.m.journals[u].remember(now, self.m.originals[body].serial, body)
        return super().forward(site, now, kind, expiry, targets, body)


class ReceiptJournal:
    """Home caches sealed endpoint receipts only. IDs are scoped to the visitor."""
    def __init__(self):
        self.entries = {}
        self.evictions = 0

    def remember(self, now, ident, ack):
        self.expire(now)
        if ack.expires <= now or ident in self.entries:
            return
        if len(self.entries) == 8:
            del self.entries[next(iter(self.entries))]
            self.evictions += 1
        self.entries[ident] = (now, ack)

    def expire(self, now):
        for k, (t, ack) in list(self.entries.items()):
            if now >= min(ack.expires, t+900*S):
                del self.entries[k]

    def select(self, now, pending, already):
        self.expire(now)
        return [self.entries[k][1] for k in dict.fromkeys(pending)
                if k in self.entries and self.entries[k][1] not in already]


def manifest(client, outstanding, now):
    candidates = sorted((p for p in outstanding if p.sender == client and p.born <= now < p.expires),
                        key=lambda p: p.serial)
    return tuple(p.serial for p in candidates[:2])


def admission(allowed, valid, target_matches, epoch, previous):
    """Abstract policy outcome. No authentication mechanism is implemented."""
    if not allowed or not target_matches or epoch <= previous:
        return "deny"
    return "commit" if valid else "check"


class Trial(a.Region):
    handoff_plan = Policy()
    roam_trial = "base"

    def install(self):
        super().install()
        self.study = Counter()
        self.journals = {u: ReceiptJournal() for u in self.guests}
        self.at_site = {u: set() for u in self.guests}
        self.gen = Counter()  # highest binding generation accepted at home
        self.position_on_route = {u:self.home[u] for u in self.guests}

    def prepare(self, beat):
        now = self.tick*B
        if self.handoff_plan.strict:
            # Motion follows the itinerary even after a failed visit. Prior
            # service ends on the last whole beat inside the overlap.
            for u in self.move_plan.pop(self.tick, ()):
                if self.moving.pop(u, None):
                    self.study["departed"] += 1
                    # The parent counts unfinished, retired visits in skipped.
                    # Separate them from never-attempted moves in the output.
                    self.log_roam["moves"] -= 1
                    self.log_roam["skipped"] += 1
                    self.offline.add(u)
                    self.waiting.pop(u, None)
                pos = self.position_on_route[u]
                dest = pos//4*4+(pos%4+1)%3
                self.position_on_route[u] = dest
                self.epochs[u] += 1
                self.moving[u] = op.Move(u, self.home[u], dest, now, self.epochs[u])
                self.log_roam["moves"] += 1
            for u, move in self.moving.items():
                if now+B > move.start+self.scenario.overlap*S:
                    self.offline.add(u)
        super().prepare(beat)
        if self.handoff_plan.rotate:
            # One opportunity per site. If this client still needs a later
            # turn, give other already-waiting clients their chance first.
            for move in self.contact.values():
                del self.moving[move.u]
                self.moving[move.u] = move
        if self.handoff_plan.strict:
            lost = (self.offline | self.block) & self.guests.keys()
            self.study["unavailable"] += len(lost)
            self.study["opportunities"] += len(self.guests)
            assert all(u in self.offline or u in self.moving or self.home[u] == dst
                       for u, dst in self.position_on_route.items())

    def commit_visit(self, m, now):
        # The last committed locator may differ from the last activated cell
        # after a missed final downlink. Release only the actual previous one.
        previous = self.directory[m.u]
        self.directory[m.u] = m.new
        self.issue(m, "ready", now)
        if previous != m.new:
            self.issue(replace(m, old=previous), "release", now)
        for stamp, kind, obj, confirmed in self.history[m.u]:
            if self.handoff_plan.selective:
                # A fresh manifest is complete only if all pending IDs fit.
                # Later receipts still need forwarding (request/response race).
                known = (kind == op.t.tr.RECEIPT and m.complete and stamp < m.snapshot
                         and self.originals[obj].serial not in m.ids)
                if known or (kind == op.t.tr.DATA and confirmed):
                    self.study["filtered_copy"] += 1
                    continue
            if op.retained(self.scenario, kind, now-stamp, confirmed) and now < obj.expires:
                path = op.path(a.HOME, a.PARENT[m.new], self.scenario.alternate(now))+(m.new,)
                self.router.control(now, op.Notice("copy", (m.u, obj), "repeat", a.HOME),
                                    path, min(180*S, obj.expires-now))

    def contact_step(self, move, site, now, width, address_size, sf):
        if move.state == "request" and (self.handoff_plan.proof or self.handoff_plan.fast):
            # A fresh target/beat binding rides in the authenticated request.
            # Reuse the existing target schedule. No dedicated beacon or free proof.
            move.ids = manifest(move.u, self.local_pending[move.u], now) if self.handoff_plan.proof else ()
            move.snapshot = now
            move.complete = len(self.local_pending[move.u]) <= len(move.ids)
            move.challenge = (site, self.tick)
            # A systematic one-in-ten missing shortcut checks the slow fallback.
            move.valid = not self.handoff_plan.cold or (self.a.seed+move.u+move.epoch) % 10 != 0
            extra = 4*len(move.ids) + 12*int(self.handoff_plan.fast)
            assert op.t.tr.rf(sf, 46+address_size+extra)+30000 <= width
            address_size += extra
        if self.handoff_plan.robust and move.state in ("request", "activate"):
            if self.radio.estimate[move.u] < 6 or now-move.start >= 5*B:
                size = 46+address_size if move.state == "request" else 64
                if op.t.tr.rf(10, size)+30000 <= width:
                    sf = 10
                    self.study["long_rf"] += 1
        return super().contact_step(move, site, now, width, address_size, sf)

    def issue(self, m, step, now):
        if step == "check" and m.state == "request":
            self.study["pending_ids"] += len(getattr(m, "ids", ()))
            if self.handoff_plan.fast:
                # The target heard a request for its current slot with a valid
                # existing roaming context. Home still authorizes every binding.
                step = admission(self.pact.allows(op.p.HOME, "dm", self.guests[m.u]),
                                 m.valid, m.challenge == (m.new, self.tick), m.epoch, self.gen[m.u])
                if step == "deny":
                    m.due = now+120*S
                    return
                self.study["fast_requests" if step == "commit" else "missing_context"] += 1
        return super().issue(m, step, now)

    def notice(self, n, site, now):
        if n.category != "binding" or n.step != "commit":
            return super().notice(n, site, now)
        u, epoch = n.key
        m = self.moving.get(u)
        if not m or m.key != n.key or m.state != n.step:
            return super().notice(n, site, now)
        assert n.origin == m.new and site == a.HOME
        if self.gen[u] == epoch:
            assert self.directory[u] == m.new
            self.issue(m, "ready", now)
            return
        assert self.gen[u] < epoch
        self.gen[u] = epoch
        if self.handoff_plan.strict:
            self.commit_visit(m, now)
        else:
            super().notice(n, site, now)
        if self.handoff_plan.proof:
            # Existing replay already covers receipts under 180 seconds.
            already = {p for stamp, kind, p, _ in self.history[u]
                       if kind == op.t.tr.RECEIPT and now-stamp < self.scenario.history*S}
            for ack in self.journals[u].select(now, m.ids, already):
                path = op.path(a.HOME, a.PARENT[m.new], self.scenario.alternate(now))+(m.new,)
                self.router.control(now, op.Notice("copy", (u, ack), "repeat", site),
                                    path, min(180*S, ack.expires-now))
                self.study["extra_proofs"] += 1

    def last_hop(self, obj, u, site, now):
        if (self.handoff_plan.proof and site == self.home[u]
                and (obj in self.originals or self.handoff_plan.selective)
                and now < obj.expires and obj.serial not in self.at_site[u]):
            # The same tower may be visited again. Fence duplicates within
            # the current attachment instead of suppressing all future returns.
            if site in obj.arrived:
                self.study["revisits"] += 1
                obj.arrived.discard(site)
            self.at_site[u].add(obj.serial)
            assert len(self.at_site[u]) <= 64
        return super().last_hop(obj, u, site, now)

    def switch(self, m, now):
        self.at_site[m.u].clear()
        return super().switch(m, now)

    def receive_down(self, delivery, pri, now, *args):
        p = delivery.post
        g = self.resident_groups.get(p)
        observe = g and op.START <= p.born < op.END and now-p.born <= 60*S
        if observe:
            before = len(g & p.heard)
        super().receive_down(delivery, pri, now, *args)
        if observe:
            self.study["g60"] += len(g & p.heard)-before


def score(m, case, seed):
    row = BASE_SCORE(m, case, seed)
    c = m.study
    c["evictions"] = sum(j.evictions for j in m.journals.values())
    for posts in m.pairings:
        if not op.START <= posts[0].born < op.END:
            continue
        close = posts[0].born+H
        for p in posts:
            guest = op.visitor(p, m.guests)
            outgoing = guest == p.sender
            weak = m.radio.tier[guest] == "weak"
            c["outgoing" if outgoing else "incoming"] += 1
            c["weak"] += weak
            if p not in m.generated or p.born >= close:
                c["blocked"] += 1
                continue
            ack = m.receipts.get(p)
            delivered = m.done.get(p.serial, close) < close
            if ack and m.done.get(ack.serial, close) < close:
                c["weak_proved"] += weak
                c["out_proved" if outgoing else "in_proved"] += 1
                continue
            x = ack if delivered else p
            direction = ("to_guest" if outgoing else "to_home") if delivered else "dm"
            stage = ("source" if m.ups.get(x,close) >= close else
                     "link" if getattr(x, "at_cell", close) >= close else "down")
            c[direction+"_"+stage] += 1
    assert c["out_proved"]+c["in_proved"] == row["guest_verified"]
    assert sum(c[k] for k in FIELDS if k.endswith(("_source","_link","_down"))) + c["blocked"] == row["guest_planned"]-row["guest_verified"]
    row.pop("setup_seconds")
    row["skipped"] -= c["departed"]
    row["moves"] += c["departed"]
    assert row["skipped"] >= 0 and row["scheduled"] == row["moves"]+row["skipped"]
    assert row["moves"] == row["finished"]+row["roam_open"]+c["departed"]
    assert c["g60"] <= row["heard"]
    row["trial"] = m.roam_trial
    assert all(c[k] >= 0 for k in FIELDS)
    if m.handoff_plan.strict:
        assert not row["skipped"] and row["finished"] == row["before_next"]
        assert 0 <= c["unavailable"] <= c["opportunities"] == len(m.guests)*1440
    row.update({k:c[k] for k in FIELDS})
    return row


def simulate(job):
    profile, label, seed = job
    with (patch.dict(a.PROFILES, {"busy1": (1,12,"healthy","ten")}),
          patch.object(a, "RegionalLedger", Ledger), patch.object(a, "Region", Trial),
          patch.object(a, "score", score),
          patch.object(Trial, "handoff_plan", POLICIES[label]), patch.object(Trial, "roam_trial", label)):
        return a.simulate((PROFILES[profile], "home", seed))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--trials", nargs="+", choices=POLICIES, default=["base"])
    p.add_argument("--profiles", nargs="+", choices=PROFILES, default=["two", "three", "five"])
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--seeds", type=int, nargs="+", default=list(op.SEEDS))
    args = p.parse_args()
    if (not __debug__ or args.workers < 1 or
            any(len(g) != len(set(g)) for g in (args.trials, args.profiles, args.seeds))):
        p.error("Use assertions, distinct cases/seeds and positive workers")
    jobs = [(profile,label,seed) for seed in args.seeds for profile in args.profiles for label in args.trials]
    traces = {}
    with args.output.open("x", newline="") as out, Pool(args.workers, maxtasksperchild=4) as pool:
        for i, row in enumerate(pool.imap(simulate, jobs)):
            match = tuple(row[k] for k in ("resident_trace", "guest_trace", "resident_planned",
                                          "guest_planned", "listeners", "samples", "alarms"))
            key = row["seed"], row["level"]
            assert traces.setdefault(key, match) == match
            if i == 0:
                writer = csv.DictWriter(out, fieldnames=row)
                writer.writeheader()
            writer.writerow(row)
            out.flush()


if __name__ == "__main__":
    main()
