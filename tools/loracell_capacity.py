#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulated data CC BY 4.0.
"""Score five-second service by originating cell, optionally filling all sensor seats."""
import argparse
from collections import Counter
import csv
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_balanced as driver
import loracell_windows as w


def observe(model, counts):
    """Attribute each ordinary DM once, including unissued replies, to its planned sender."""
    rows = [Counter() for _ in model.users]
    for group in model.groups:
        opened = group[0].born
        if not w.START <= opened < w.END:
            continue
        close = opened + w.H
        for post in group:
            row = rows[model.home[post.sender]]
            row['all_planned'] += 1
            proof = model.receipts.get(post)
            at = model.done.get(proof.serial, close) if proof else close
            if at < close:
                assert proof.heard == {post.sender} and model.done[post.serial] < at
                row['all_verified'] += 1
                row['proof60'] += at - post.born <= 60*w.S
    for user, born in model.issued:
        if w.START <= born < w.END:
            row = rows[model.home[user]]
            row['samples'] += 1
            if (user, born) in model.landed:
                row['landed'] += 1
                row['fresh'] += model.landed[user, born] - born < 180*w.S
    for alarm in model.alarms:
        if w.START <= alarm.born < w.END:
            row = rows[model.home[alarm.sender]]
            row['alarm_n'] += 1
            row['alarm180'] += model.alarm_done.get(alarm, alarm.expires+1) - alarm.born <= 180*w.S
    keys = ('all_planned','all_verified','proof60','samples','landed','fresh','alarm_n','alarm180')
    for k in keys:
        assert sum(r[k] for r in rows) == counts[k], k
    for i, r in enumerate(rows):
        n = len(model.enrolled.intersection(model.users[i]))
        assert r['samples'] == 40*n
        yield dict(site=i, role=model.cells[i]['role'], seats=len(model.users[i]), clients=n,
                   **{k:r[k] for k in keys})


def trial(job):
    folder, load, graph, seed, full = job
    label = 'full' if full else 'standard'
    original, score = w.Service.subscribers, w.metrics
    result = []

    def roster(model):
        original(model)
        if full:
            # Keep the ordinary DM and group participants. Priority users are
            # still drawn by the stock model from the entire new population.
            for seats in model.users:
                model.enrolled.update(seats)

    def measure(model):
        r = score(model)
        result.extend(dict(load=load, graph=graph, seed=seed, roster=label, hours=2, **row)
                      for row in observe(model, r['counts']))
        return r

    with patch.object(w.Service, 'subscribers', roster), patch.object(w, 'metrics', measure):
        record = driver.simulate(folder/label, 'idle', load, 'priority', graph, seed)
    assert len(result) == 24 and record['hours'] == 2 and record['boards'] == 28
    assert record['counts']['slots'] == 23040
    return result


def main():
    if not __debug__:
        raise SystemExit('Run with assertions enabled')
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output', type=Path, help='New directory for raw JSON and cells.csv')
    cli.add_argument('--loads', nargs='+', choices=driver.LOADS, default=['light'])
    cli.add_argument('--graphs', nargs='+', choices=driver.GRAPHS, default=['ring'])
    cli.add_argument('--seeds', nargs='+', type=int, default=[61305])
    cli.add_argument('--fill', action='store_true', help='Also run the full sensor roster stress test')
    cli.add_argument('--workers', type=int, default=1)
    args = cli.parse_args()
    if args.workers < 1 or any(len(x) != len(set(x)) for x in (args.loads, args.graphs, args.seeds)):
        cli.error('Use a positive worker count and distinct loads, graphs and seeds')
    full = (False, True) if args.fill else (False,)
    jobs = list(product([args.output], args.loads, args.graphs, args.seeds, full))
    args.output.mkdir(parents=True)
    (args.output/'standard').mkdir()
    if args.fill:
        (args.output/'full').mkdir()
    with Pool(args.workers) as pool, (args.output/'cells.csv').open('x', newline='') as f:
        for i, rows in enumerate(pool.imap(trial, jobs), 1):
            if i == 1:
                writer = csv.DictWriter(f, fieldnames=rows[0])
                writer.writeheader()
            writer.writerows(rows)
            print(i, len(jobs), *jobs[i-1][1:], flush=True)


if __name__ == '__main__':
    main()
