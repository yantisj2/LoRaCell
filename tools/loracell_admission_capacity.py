#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Generated data CC BY 4.0.
"""One isolated admission window per site. No application or roaming traffic."""
import argparse
import csv
import math
import sys
from collections import deque
from functools import cache
from pathlib import Path
from random import Random

import qk_slots
from qk_cell import rf

# The historical replay imports its sibling modules as top-level names.
sys.path.insert(0, str(Path(qk_slots.__file__).parent / 'loracell_onboarding'))
try:
    import admission
    import restore
finally:
    sys.path.pop(0)

FRAME = 10
US = 1_000_000
MODES = ('open', 'invite', 'booked', 'renew', 'stagger', 'restart')
SEEDS = (61305, 61319, 61330, 61342)
ROSTER = {'SR': 24, 'MR': 48}


@cache
def control(phase):
    _, frame = qk_slots.build(qk_slots.PLANS['pack'], phase)
    assert frame['grant_budget_us']['LR'] >= admission.WIDTH
    assert frame['start_us'] <= restore.UP[0]
    return frame


class Site:
    # The only other radio work here is the unloaded SR feeder. Keep its
    # reserved turns between the restart blocks, independent of public grants.
    events = ()
    turns = (4_000_000, 4_500_000, 5_000_000, 5_500_000)

    def __init__(self, role, mode, seed, loss):
        self.site = 0 if role == 'MR' else 4
        self.arm = 'safe_booked' if mode == 'booked' else mode
        self.safe = mode in ('open', 'invite', 'booked', 'restart')
        policy = {'invite': 'invited', 'booked': 'invited', 'restart': 'burst'}
        self.s = admission.Scheduler(self, policy.get(mode, 'roster'), seed, rf)
        self.rng = Random(seed + 185002)
        self.loss = loss
        self.a = self  # Restore.audit reads the parent frame and event list.
        self.reopen = {self.site: 3}
        self.restore = restore.Restore(self)
        self.pipe = (deque(), deque())
        self.access_us = self.feeder_us = self.records = 0
        width = rf(7, 216) + admission.GUARD
        assert self.turns[0] >= restore.UP[1]
        assert all(a + width <= b for a, b in zip(self.turns, (*self.turns[1:], restore.DOWN[0])))

    def burst(self, i):
        return self.arm == 'restart' and self.reopen[i] <= self.tick < self.reopen[i] + restore.LENGTH

    def partition(self, i, tick):
        return self.arm == 'restart'

    def allowed(self, i, tick, kind):
        age = tick - self.reopen[i]
        return not self.partition(i, tick) or (kind != 'new') == (age < 36 or age % 4 == 0)

    def up(self, i):
        return self.arm != 'restart' or self.tick >= self.reopen[i]

    def charge(self, i, us):
        self.access_us += us

    def page(self, x):
        if x.seq not in self.seen:
            self.seen[x.seq] = self.rng.random() >= self.loss
        return self.seen[x.seq]

    def decode(self, x, sf, up):
        return self.rng.random() >= self.loss

    def finish(self, x):
        assert x.seq in self.s.committed

    def exchange(self, x, when, back):
        step = x.step + int(back)
        for part in range(math.ceil(x.size[step] / 48)):
            self.pipe[back].append((when, (x.seq, x.attempts, step, part)))

    def feeder(self):
        # Two SF7 packets each way. Complete all fragments before advancing
        # either half of the exchange. Replies are visible next frame.
        for offset, queue in zip(self.turns, self.pipe * 2):
            now = self.tick * FRAME * US + offset
            parts = []
            while queue and queue[0][0] <= now and len(parts) < 4:
                parts.append(queue.popleft()[1])
            if parts:
                cost = rf(7, 24 + 48 * len(parts))
                self.feeder_us += cost
                self.records += len(parts)
                for key in parts:
                    self.s.delivered(key, now + cost)

    def run(self, end):
        starts = sorted(self.s.arrivals, reverse=True)
        tick = starts[-1]
        while tick < end:
            self.tick = tick
            self.frame = control(tick % 18)
            self.seen = {}
            if starts and tick == starts[-1]:
                starts.pop()
            self.s.begin(tick)
            if self.site == 4:
                self.feeder()
            tick += 1
            if not self.s.live and not any(self.pipe):
                if not starts:
                    break
                tick = starts[-1]


def trial(role, mode, seed, loss, n, seconds=3600):
    if role not in ROSTER or mode not in MODES or not 0 <= loss <= 1:
        raise ValueError('invalid site, workload or loss')
    if not 1 <= n <= 32767 or (mode == 'restart' and n > ROSTER[role]):
        raise ValueError('population exceeds directory or restart roster')
    if seconds < FRAME or seconds % FRAME:
        raise ValueError('duration must cover whole authorization frames')
    site = Site(role, mode, seed, loss)
    s = site.s
    starts = Random(seed + 87932)
    if mode == 'stagger':
        seconds = 30 * admission.DAY * FRAME
    for u in range(n):
        kind, start = 'new', 0
        if mode == 'restart':
            kind, start = 'boot', site.reopen[site.site]
        elif mode in ('stagger', 'renew'):
            kind = 'renew'
            if mode == 'stagger':
                start = admission.renewal(starts)
        s.add(site.site, u, kind, start)
    site.run(seconds // FRAME)
    waits = sorted((x.done - (x.start if mode == 'stagger' else 0)) * FRAME
                   for x in s.jobs if 0 <= x.done <= seconds // FRAME)
    done = len(waits)
    c = s.count
    assert site.access_us == c['signal_us'] + c['reply_us']
    assert done <= len(s.committed) <= n and c['table_peak'] <= admission.LIMIT

    def percentile(fraction):
        rank = math.ceil(fraction * n)
        return waits[rank - 1] if done >= rank else None

    return dict(role=role, mode=mode, seed=seed, loss=loss, n=n, seconds=seconds,
                committed=len(s.committed), done=done, pending=n-done,
                completed_per_s=round(done / seconds, 9),
                by80=sum(t <= 80 for t in waits), by900=sum(t <= 900 for t in waits),
                p50_s=percentile(.5), p95_s=percentile(.95), all_s=percentile(1),
                attempts=c['attempts'], collision_tx=c['colliders'], table_peak=c['table_peak'],
                client_us=c['ul_us'], signal_us=c['signal_us'], grant_us=c['reply_us'],
                feeder_records=site.records, feeder_us=site.feeder_us,
                total_tx_us=c['ul_us'] + site.access_us + site.feeder_us)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--roles', nargs='+', choices=ROSTER, default=tuple(ROSTER))
    parser.add_argument('--modes', nargs='+', choices=MODES, default=MODES)
    parser.add_argument('--seeds', nargs='+', type=int, default=SEEDS)
    parser.add_argument('--loss', nargs='+', type=float, default=(0.0, .05))
    parser.add_argument('--clients', nargs='+', type=int, help='default sizes depend on mode')
    parser.add_argument('--seconds', type=int, default=3600, help='burst cutoff, stagger always uses 30 days')
    args = parser.parse_args()
    if not __debug__:
        parser.error('enable assertions')
    writer = None
    for role in args.roles:
        for mode in args.modes:
            sizes = {'restart': (ROSTER[role],), 'stagger': (1024, 4096)}
            for n in args.clients or sizes.get(mode, (1, 24, 48, 125, 500)):
                for loss in args.loss:
                    for seed in args.seeds:
                        row = trial(role, mode, seed, loss, n, args.seconds)
                        if writer is None:
                            writer = csv.DictWriter(sys.stdout, list(row), lineterminator='\n')
                            writer.writeheader()
                        writer.writerow(row)


if __name__ == '__main__':
    main()
