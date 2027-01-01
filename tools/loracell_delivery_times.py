#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Replay the indicated target tests, timing all planned messages, including misses."""
import argparse
from collections import Counter, defaultdict
import csv
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

from loracell_targets import trial, w, save


def deadline(hist, plans, per_mille):
    """Earliest tenth of a second covering this fraction of all offered turns."""
    assert 0 <= sum(hist.values()) <= plans
    if not plans:
        return ''
    heard = 0
    for tick, count in sorted(hist.items()):
        heard += count
        if heard * 1000 >= plans * per_mille:
            return f'{tick / 10:.1f}'
    return ''


def replay(ref):
    observe = w.metrics
    hist = {}
    times = {}

    def timed(model):
        outcome = observe(model)
        for name in ('dm', 'proof'):
            hist[name] = Counter(outcome['hist'][name])
            for sec in (5, 10, 30, 60, 180, 600, 1800):
                times[f'{name}{sec}'] = sum(n for t, n in hist[name].items() if t <= sec * 10)
        # The regular summary exports only the 60 s group count.
        for sec in (10, 30, 60):
            key = f'regional{sec}'
            times[key] = model.group_time[key]
        return outcome

    with patch.object(w, 'metrics', timed):
        row = trial((ref['service'], ref['policy'], ref['level'], ref['graph'], int(ref['seed'])))
    assert all(str(v) == ref[k] for k, v in row.items())
    assert all(row[k] == v for k, v in times.items() if k in row)
    assert times['regional10'] <= times['regional30'] <= row['regional60']
    assert times['proof10'] <= times['dm10']
    keys = ('service', 'policy', 'level', 'graph', 'seed', 'all_planned', 'all_delivered',
            'all_verified', 'regional_wanted', 'regional_heard')
    return {**{k: row[k] for k in keys}, **times}, hist


def measure(rows):
    totals = Counter()
    hists = defaultdict(Counter)
    for row, hist in rows:
        key = row['service'], row['policy'], row['level']
        totals[key] += row['all_planned']
        for kind, h in hist.items():
            hists[key, kind].update(h)
        yield row
    for (key, kind), hist in hists.items():
        if totals[key]:
            print(*key, kind, 'seconds to 50%, 95%, 99%, 99.9% of all plans',
                  *(deadline(hist, totals[key], n) or 'miss' for n in (500, 950, 990, 999)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    if not __debug__ or args.workers < 1:
        parser.error('Enable assertions and specify positive workers')
    source = Path(__file__).resolve().parents[1] / 'docs/capacity/targets.csv'
    with source.open() as f:
        refs = [r for r in csv.DictReader(f) if
                (r['level'] == 'half' and r['policy'] in ('default', 'late')) or
                (r['service'] == 'group' and r['level'] in ('480', '960'))]
    assert len(refs) == 120
    with Pool(args.workers) as pool:
        save(args.output, measure(pool.imap(replay, refs)))
