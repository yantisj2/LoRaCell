#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Isolated handoff bursts and vehicle trackers on the 28-radio operator ring."""
import argparse
import csv
from dataclasses import dataclass, replace
from math import ceil
from pathlib import Path
from random import Random
from unittest.mock import patch

import loracell_roam_sf10 as sf

op, B, S = sf.op, sf.B, sf.S
SEEDS = (81500, 81501, 81502, 81503)
BURST = 180
DRIVE = 1800
FIX = 30


@dataclass(frozen=True)
class Case:
    seats: int
    speed: int | None = None
    spacing: int = 0
    overlap: int = 0
    fix_s: int = FIX
    latest_only: bool = False
    align: bool = False

    def __post_init__(self):
        if self.align and self.fix_s != 180:
            raise ValueError("One aligned sample per 180 s calendar")
        if self.fix_s <= 0 or self.fix_s % 10 or DRIVE % self.fix_s:
            raise ValueError('Fix interval must use whole frames and divide the drive duration')

    @property
    def dual_s(self):
        return self.overlap * 3.6 / self.speed if self.speed else 0

    @property
    def seconds(self):
        return BURST if self.speed is None else DRIVE


def crossings(case, phase):
    # Round cumulative time up once per crossing, preserving the mean pace.
    if not case.speed:
        if case.speed is None:
            yield 0
        return
    distance = phase
    while distance * 3.6 < DRIVE * case.speed:
        yield ceil(distance * 36 / (case.speed * 100))
        distance += case.spacing


class Isolated(sf.Fallback):
    handoff_plan = sf.rp.POLICIES["rotate"]
    sf10_plan = sf.PLANS["fixed"]

    def install(self):
        case = self.study_case
        self.pact = replace(self.pact, dialogs=0, sensors=case.seats if case.speed is not None else 0,
                            local_sink=True)
        super().install()
        self.traffic.clear()
        self.enrolled.clear()  # Disable native periodic sampling. Inject only GPS below.
        self.move_plan.clear()
        self.stop = self.first + case.seconds * S // B
        self.router.end = self.stop * B
        self.starts = {}
        self.delays = {}
        self.fix_phase = {}
        assert B == 10*S and len(self.guests) == 12 * case.seats
        for u in sorted(self.guests):
            rng = Random(self.a.seed*100000 + u)
            phase = rng.randrange(1000) * case.spacing // 1000
            self.starts[u] = [self.first + k for k in crossings(case, phase)
                              if self.first + k < self.stop]
            for tick in self.starts[u]:
                self.move_plan[tick].append(u)
            if case.speed is not None:
                self.fix_phase[u] = rng.randrange(case.fix_s//10)

    def prepare(self, beat):
        if self.study_case.align and (self.tick-self.first) % 18 == 0:
            # Use only the last activated seat known at cycle start.
            # A move can invalidate this choice before the scheduled uplink.
            assert beat == 0
            row_beat = {row: tick for tick, row in op.t.b.ROWS.items()}
            for u in self.fix_phase:
                slot = self.users[self.home[u]].index(u)
                self.fix_phase[u] = row_beat[slot // op.t.b.PRIMARY["SR"]]
        for u, phase in self.fix_phase.items():
            if (self.tick-self.first) % (self.study_case.fix_s//10) == phase:
                queue = self.records[u]
                if len(queue) == (1 if self.study_case.latest_only else 4):
                    queue.popleft()
                    self.stats["sensor_overwritten"] += 1
                queue.append(self.tick*B)
                self.issued.add((u, self.tick*B))
                self.stats["samples"] += 1
        super().prepare(beat)

    def switch(self, m, now):
        super().switch(m, now)
        self.delays[m.u, m.start//B] = (now-m.start)//S


def run(case, seed):
    scenario = replace(sf.a.replay.BASE, cap=case.seats, interval=0, overlap=case.dual_s)
    with (patch.dict(op.CASES, {"isolated":scenario}), patch.object(op, "Operator", Isolated),
          patch.object(op, "Router", sf.rp.Ledger), patch.object(Isolated, "study_case", case, create=True),
          patch.object(op, "measure", lambda model, *_: model)):
        model = op.simulate(("isolated", seed))
    assert not model.posts and model.stats["samples"] == len(model.issued)
    assert len(model.issued) == len(model.fix_phase) * (DRIVE//case.fix_s)
    assert set(model.landed) <= model.issued
    assert model.stats["sensor_core"] == len(model.landed)
    assert len(model.delays) == model.log_roam["moves"] - len(model.moving)
    assert sum(map(len, model.starts.values())) == len(model.delays) + len(model.moving) + model.study["departed"]
    return model


def p95(values):
    return sorted(values)[ceil(.95*len(values))-1] if values else ""


def longest_pause(start, end, deliveries):
    """Only a newer fix advances the display. Count both censored ends."""
    previous, newest, longest = start, -1, 0
    for arrival, born in sorted(deliveries):
        assert start <= born <= arrival <= end
        if born > newest:
            longest = max(longest, arrival-previous)
            previous, newest = arrival, born
    return max(longest, end-previous)


def summarize(case, models, weak=False):
    moves = clients = samples = landed = fresh = silent = 0
    waits, gaps, ages = [], [], []
    for m in models:
        users = m.weak_visitors if weak else m.guests
        clients += len(users)
        moves += sum(len(m.starts[u]) for u in users)
        waits.extend(t for (u, _), t in m.delays.items() if u in users)
        if case.speed is not None:
            updates = {u: [] for u in users}
            samples += sum(u in users for u, _ in m.issued)
            for (u, born), arrival in m.landed.items():
                if u in users:
                    updates[u].append((arrival, born))
                    landed += 1
                    fresh += arrival-born <= 60*S
                    ages.append((arrival-born)/S)
            for deliveries in updates.values():
                silent += not deliveries
                gaps.append(longest_pause(m.first*B, m.stop*B, deliveries)/S)
    timely = sum(t <= 60 for t in waits)
    seconds = len(models)*case.seconds
    return dict(mode="tracker" if case.speed is not None else "burst", cohort="weak" if weak else "all",
                seeds=" ".join(str(m.a.seed) for m in models), per_site=case.seats,
                km_h=case.speed or 0, spacing_m=case.spacing,
                overlap_m=case.overlap, overlap_s=round(case.dual_s, 3),
                seconds_per_run=case.seconds, clients=clients, moves=moves, activated=len(waits),
                failed=moves-len(waits), by60=timely, by120=sum(t <= 120 for t in waits),
                by_overlap=sum(t <= case.dual_s for t in waits) if case.speed else "",
                activated_s=round(len(waits)/seconds, 5), wait95_s=p95(waits),
                wait_max_s=max(waits, default=""), fixes=samples, landed=landed, fresh60=fresh,
                age95_s=round(p95(ages), 2) if ages else "", silent=silent,
                pause95_s=round(p95(gaps), 2) if gaps else "",
                pause95_m=round(p95(gaps)*case.speed/3.6) if gaps else "",
                fix_s=case.fix_s if samples else "",
                queue=("latest" if case.latest_only else "fifo") if samples else "",
                phase=("seat" if case.align else "random") if samples else "")


def cases():
    for seats in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 16):
        yield Case(seats)
    yield Case(2, 0)
    for spacing in (1000, 3000):
        for overlap in (100, 500):
            for speed in (30, 60, 100, 130):
                yield Case(2, speed, spacing, overlap)

    # Keep phase, clients and route matched for queue changes.
    for case in (Case(2, 0), Case(2, 30, 1000, 100), Case(2, 60, 1000, 100)):
        yield replace(case, latest_only=True)
        yield replace(case, fix_s=180)
        yield replace(case, fix_s=180, align=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("x", newline="") as stream:
        writer = None
        for case in cases():
            models = [run(case, seed) for seed in SEEDS]
            for weak in (False, True):
                row = summarize(case, models, weak)
                if writer is None:
                    writer = csv.DictWriter(stream, fieldnames=row, lineterminator="\n")
                    writer.writeheader()
                writer.writerow(row)
            stream.flush()


if __name__ == "__main__":
    main()
