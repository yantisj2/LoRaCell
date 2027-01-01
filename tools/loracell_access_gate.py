#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Gate new client conversations on the existing grant. Preserve offered demand."""
import argparse
from collections import Counter
import csv
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_site_capacity as site
import loracell_targets as targets
from loracell_targets import SEEDS, GRAPHS, w, save, meets

B, S = w.B, w.S


class Budget:
    """Seconds of credit, debited once per first upload. No mid-frame feedback."""
    def __init__(self, interval, burst):
        self.interval = interval
        self.limit = self.credit = interval * burst

    def grant(self):
        self.credit = min(self.limit, self.credit + B // S)
        return self.credit >= self.interval

    def accept(self):
        # Several starts can use the same grant. Carry all debt forward.
        self.credit -= self.interval


class Gate:
    interval = 0
    wait = 30
    gate_burst = 6
    gate_cells = ()

    def install(self):
        super().install()
        assert set(self.gate_cells) <= set(range(len(self.cells)))
        self.openers = {g[0] for g in self.groups}
        self.budgets = [Budget(self.interval, self.gate_burst) for _ in self.cells]
        self.pending_start = {}
        self.accepted_at = {}
        self.blocked = set()
        self.deferred = set()
        self.closed_frames = 0

    def prepare(self, beat):
        super().prepare(beat)
        self.allow = [b.grant() for b in self.budgets]
        if w.START <= self.tick * B < w.END:
            self.closed_frames += self.allow.count(False)
        # Only a client with an unsent request wakes to recheck the next grant.
        self.check.update(self.pending_start)

    def route(self, post, cell, targets, now):
        if (post in self.openers and post not in self.ups and
                (not self.gate_cells or cell in self.gate_cells)):
            assert cell == self.home[post.sender]
            self.budgets[cell].accept()
        return super().route(post, cell, targets, now)

    def arrive(self, post):
        # Existing exchanges, receipts, sensor jobs, priority and group work
        # never compete for new-session permission.
        if post not in self.openers:
            return super().arrive(post)
        u = post.sender
        now = max(self.tick * B, post.born)
        if self.interval and (not self.gate_cells or self.home[u] in self.gate_cells):
            if u in self.pending_start and self.pending_start[u] is not post:
                self.blocked.add(post)
                return
            if not (self.hears(u) and self.allow[self.home[u]]):
                if (self.tick + 1) * B <= post.born + self.wait * S:
                    self.deferred.add(post)
                    self.pending_start[u] = post
                    self.traffic[self.tick + 1].append(post)
                else:
                    self.pending_start.pop(u, None)
                    self.blocked.add(post)
                return
            self.pending_start.pop(u, None)
        self.accepted_at[post] = now
        # Keep birth and expiry unchanged. Failed or blocked replies still count.
        return super().arrive(post)


class Venue(Gate, site.Repair):
    pass


class Region(Gate, w.Service):
    pass


def account(m):
    cohort = {p for p in m.openers if w.START <= p.born < w.END}
    allowed = cohort.intersection(m.accepted_at)
    denied = cohort.intersection(m.blocked)
    assert not allowed & denied and allowed | denied == cohort
    assert allowed == cohort.intersection(m.generated)
    starts = {p.sender for p in cohort}
    admitted = {p.sender for p in allowed}
    waits = [m.accepted_at[p] - p.born for p in allowed]
    assert all(0 <= t <= m.wait * S for t in waits)
    return dict(starters=len(starts), served=len(admitted), waited=len({p.sender for p in cohort & m.deferred}),
                starts=len(cohort), allowed=len(allowed), denied=len(denied),
                delayed=sum(t > 0 for t in waits), delay_us=sum(waits), closed=m.closed_frames)


def trial(job):
    service, level, graph, seed, seconds, wait, burst, focus = job
    stats = {}
    regional = service == 'mixed'
    module, name = (w, 'Service') if regional else (site, 'Repair')
    cls = Region if regional else Venue
    score = module.metrics if regional else module.score

    def observe(model, *args):
        assert model.gate_burst == burst and model.interval == seconds and model.wait == wait
        stats.update(account(model))
        return score(model, *args)

    with patch.multiple(cls, interval=seconds, wait=wait, gate_burst=burst, gate_cells=focus), \
            patch.object(module, name, cls), patch.object(module, 'metrics' if regional else 'score', observe):
        if regional:
            row = targets.trial(('mixed', 'default', level, graph, seed))
            stats.update(planned=row['all_planned'], ten=row['dm10'], verified=row['all_verified'],
                         delivered=row['all_delivered'], peak_us=row['peak_us'], trace=row['trace'])
        else:
            lanes = 2 if service == 'peer' else 0
            cells = 4 if lanes else 1
            p = site.Profile(cells, lanes, 6 if lanes else 2, 24*cells, int(level), 'dm', graph)
            row = site.trial((p, seed))
            stats.update((k, row[k]) for k in ('planned', 'ten', 'verified', 'delivered'))
            stats.update(peak_us=max(row['access_peak_us'], row['relay_peak_us']), trace='')
    n = stats['allowed'] * 6
    assert stats['planned'] == stats['starts'] * 6
    assert row['proof60'] <= stats['verified'] <= stats['delivered'] <= n
    assert stats['ten'] <= stats['delivered'] and stats['peak_us'] <= 1800*S
    return dict(service=service, level=level, graph=graph, seed=seed, hours=2,
                focus='-'.join(map(str, focus)) or 'all', sites=24 if regional else 2, interval=seconds, wait=wait, burst=burst,
                **stats, admitted=n, dm_pass=meets(stats['verified'], n, 999),
                **{k:row.get(k, 0) for k in ('proof60', 'samples', 'landed', 'fresh', 'alarm_n',
                  'alarm180', 'urgent_n', 'urgent_verified', 'regional_wanted','regional60','regional_heard')})


def report(rows):
    totals = {}
    trace = {}
    for r in rows:
        workload = tuple(r[k] for k in ('service','level','graph','seed'))
        offer = tuple(r[k] for k in ('planned','starters','trace','samples','regional_wanted','alarm_n','urgent_n'))
        assert trace.setdefault(workload, offer) == offer
        key = tuple(r[k] for k in ('service','level','focus','interval','wait','burst'))
        c = totals.setdefault(key, Counter())
        c['runs'] += 1
        c['exposure'] += int(r['hours']) * (1 if r['service'] == 'mixed' else int(r['sites']))
        for k in ('planned','ten','verified','admitted','dm_pass','proof60','delay_us','allowed','delayed',
                  'starters','served','regional_wanted','regional_heard','alarm_n','alarm180','samples','landed'):
            c[k] += int(r[k] or 0)
    for key, c in totals.items():
        def pct(field, total):
            return f"{100*c[field]/c[total]:.4f}%" if c[total] else 'n/a'
        print(*key, 'offered/admitted/confirmed per hour',
              *(round(c[k]/c['exposure'], 2) for k in ('planned','admitted','verified')),
              '10s', pct('ten','admitted'), '60s receipt', pct('proof60','admitted'),
              'final', pct('verified','admitted'), f"{c['dm_pass']}/{c['runs']}",
              'of original demand', pct('verified','planned'), 'clients served', pct('served','starters'),
              'group', pct('regional_heard','regional_wanted'), 'alarms', pct('alarm180','alarm_n'),
              'sensors', pct('landed','samples'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('service', choices=('cell','peer','mixed'))
    parser.add_argument('--levels', nargs='+')
    parser.add_argument('--intervals', nargs='+', type=int, default=[0, 20, 25])
    parser.add_argument('--focus', type=int, nargs='+', default=[], help='only gate these cell indices')
    parser.add_argument('--wait', type=int, default=30)
    parser.add_argument('--burst', type=int, default=6)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--seeds', type=int, nargs='+', default=SEEDS)
    args = parser.parse_args()
    levels = args.levels or dict(cell=['1050','1800','2400'],peer=['7200'],mixed=['ten'])[args.service]
    graphs = dict(cell=['site'],peer=['peer'],mixed=GRAPHS)[args.service]
    if (not __debug__ or min(args.intervals) < 0 or args.burst < 1 or not 0 <= args.wait <= 120
            or args.workers < 1 or any(len(set(a)) != len(a) for a in (levels,args.intervals,args.seeds,args.focus))):
        parser.error('Require assertions, unique inputs, nonnegative intervals and 0–120 s wait')
    args.output.mkdir(parents=True)
    jobs = product([args.service], levels, graphs, args.seeds, args.intervals, [args.wait], [args.burst], [tuple(sorted(args.focus))])
    path = args.output / 'trials.csv'
    with Pool(args.workers) as pool:
        save(path, pool.imap(trial, jobs))
    with path.open() as f:
        report(csv.DictReader(f))
