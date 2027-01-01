#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original CSV data CC BY 4.0.
"""Paired 24-site sensitivity. Which authority has to see a moving client's proof?"""
import argparse
from collections import Counter
import csv
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_operator as op
import loracell_visit_replay as replay

B, S, HOME = op.B, op.S, op.HOME
REGIONAL = 1
PARENT = op.t.PARENT
PROFILES = {
    "hour": (60, 300, "healthy", "eighth"),
    "drive": (2, 12, "healthy", "eighth"),
    "cut": (2, 12, "repair", "eighth"),
    "isolated": (2, 12, "partition", "eighth"),
    "busy": (2, 12, "healthy", "ten"),
    "three": (3, 12, "healthy", "eighth"),
    "five": (5, 12, "healthy", "eighth"),
    "busy3": (3, 12, "healthy", "ten"),
    "busy5": (5, 12, "healthy", "ten"),
    "ten": (10, 12, "healthy", "eighth"),
    "fifteen": (15, 12, "healthy", "eighth"),
    "busy10": (10, 12, "healthy", "ten"),
    "busy15": (15, 12, "healthy", "ten"),
}
OPTIONS = ("home", "offer", "anchor", "combined")


def authority(option, target, step):
    if option in ("offer", "combined") and step in ("check", "grant"):
        return PARENT[target]
    return REGIONAL if option in ("anchor", "combined") else HOME


def between(a, b, detour):
    return op.path(a, b, detour) if a != b else (a,)


class RegionalLedger(op.Router):
    def forward(self, site, now, kind, expiry, targets, body):
        # Only the delegated authority knows the current attachment. No locator
        # read at home on inbound packets. The return leg takes its normal route.
        if (self.m.delegated and site == HOME and len(targets) == 1
                and kind in (op.t.tr.DATA, op.t.tr.RECEIPT)):
            u = op.visitor(body, self.m.guests)
            if u is not None and body.sender != u:
                n = op.Notice("waypoint", (u, body, kind, expiry), "resolve", HOME)
                route = between(HOME, REGIONAL, self.m.scenario.alternate(now))
                self.stage_leg(now, kind, expiry, (REGIONAL,), op.r.Leg(n, route, 0))
                return
        return super().forward(site, now, kind, expiry, targets, body)

    def deliver(self, item, up, i, now):
        leg = item[-1]
        if (self.m.delegated and isinstance(leg, op.r.Leg) and not isinstance(leg.body, op.Notice)
                and self.edges[i][int(up)] == HOME and item[1] == op.t.tr.RECEIPT
                and leg.body.sender in self.m.guests):
            # Home is no longer the holder of replay history. No oracle marking
            # an unresolved message at the delegate from a proof received elsewhere.
            return op.r.RegionalRouter.deliver(self, item, up, i, now)
        return super().deliver(item, up, i, now)


class Region(op.Operator):
    option = "home"

    def install(self):
        super().install()
        self.delegated = self.option in ("anchor", "combined")
        self.locator = REGIONAL if self.delegated else HOME
        self.counters = Counter()
        self.resolved = {}
        self.generation = Counter()

    def issue(self, m, step, now):
        if self.option == "home":
            return super().issue(m, step, now)
        target = m.old if step == "release" else m.new
        auth = authority(self.option, m.new, step)
        route = (target,)+between(PARENT[target], auth, self.scenario.alternate(now))
        if step in ("ready", "grant", "release"):
            route = route[::-1]
        self.router.control(now, op.Notice("binding", m.key, step, m.new), route)
        if step != "release":
            m.state, m.due = step, now+120*S

    def notice(self, n, site, now):
        if n.category == "waypoint":
            assert self.delegated and site == REGIONAL
            u, obj, kind, expiry = n.key
            if obj.serial in self.resolved:
                self.counters["duplicate"] += 1
                return
            if len(self.resolved) == 4096:
                self.resolved = {i: t for i, t in self.resolved.items() if t > now}
            assert len(self.resolved) < 4096
            self.resolved[obj.serial] = expiry
            self.counters["resolved"] += 1
            self.history[u].append((now, kind, obj, False))
            dest = self.directory[u]
            hub = PARENT[dest]
            if hub == site:
                self.router.routes[site, dest].put((now, kind, expiry, (dest,), obj), self.router.c)
            else:
                route = between(site, hub, self.scenario.alternate(now))
                self.router.stage_leg(now, kind, expiry, (dest,), op.r.Leg(obj, route, 0))
            return
        if n.category != "binding" or n.step not in ("check", "commit") or self.option == "home":
            return super().notice(n, site, now)
        u, epoch = n.key
        m = self.moving.get(u)
        if not m or m.key != n.key or n.step != m.state:
            self.log_roam["late_control"] += 1
            return
        assert site == authority(self.option, m.new, n.step)
        if n.step == "check":
            # A preconfigured trust relationship allows an offer only.
            self.issue(m, "grant", now)
        elif not self.delegated:
            super().notice(n, site, now)
        elif self.directory[u] == m.new:
            assert self.generation[u] == epoch
            self.issue(m, "ready", now)
        else:
            assert self.directory[u] == m.old and self.generation[u] < epoch
            self.generation[u] = epoch
            self.directory[u] = m.new
            self.issue(m, "ready", now)
            self.issue(m, "release", now)
            for stamp, kind, obj, confirmed in self.history[u]:
                if op.retained(self.scenario, kind, now-stamp, confirmed) and now < obj.expires:
                    route = between(site, PARENT[m.new], self.scenario.alternate(now))+(m.new,)
                    self.router.control(now, op.Notice("copy", (u, obj), "repeat", site),
                                        route, min(180*S, obj.expires-now))

    contact_step = replay.quick_offer


MEASURE = op.measure


def score(m, case, seed):
    row = MEASURE(m, case, seed)
    deadline = m.scenario.interval*60
    scheduled = row["moves"] + row["skipped"]
    assert scheduled == len(m.guests)*4*3600//deadline
    assert len(m.guests) == 24 and m.test.boards == 28
    return dict(row, scheduled=scheduled,
                before_next=sum(delay < deadline for delay in m.durations),
                under60=sum(delay <= 60 for delay in m.durations),
                waypoint_us=m.router.c["waypoint_us"], resolved=m.counters["resolved"],
                duplicates=m.counters["duplicate"])


def simulate(job):
    label, option, seed = job
    interval, overlap, mode, level = PROFILES[label]
    name = label+"-"+option
    scenario = replace(replay.BASE, interval=interval, overlap=overlap, mode=mode, level=level)
    with (patch.dict(op.CASES, {name: scenario}), patch.object(op, "Operator", Region),
          patch.object(op, "Router", RegionalLedger), patch.object(Region, "option", option),
          patch.object(op, "measure", score)):
        return op.simulate((name, seed))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--profiles", choices=PROFILES, nargs="+", default=list(PROFILES))
    p.add_argument("--options", choices=OPTIONS, nargs="+", default=list(OPTIONS))
    p.add_argument("--seeds", type=int, nargs="+", default=list(op.SEEDS))
    p.add_argument("--workers", type=int, default=1)
    a = p.parse_args()
    if not __debug__ or a.workers < 1 or any(len(set(g)) != len(g) for g in (a.profiles, a.options, a.seeds)):
        p.error("Use assertions, distinct cases and seeds, and positive workers")
    jobs = [(label, opt, seed) for seed in a.seeds for label in a.profiles for opt in a.options]
    traces = {}
    with a.output.open("x", newline="") as out, Pool(a.workers, maxtasksperchild=4) as pool:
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
