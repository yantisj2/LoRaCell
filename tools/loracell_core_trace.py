#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation tables CC BY 4.0.
"""Observe unused SF9 and Wi-Fi appointments without changing native packet results."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from multiprocessing import Pool
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import loracell_outage as sim
from loracell_interregion import parcel

r2 = sim.r2
START, END, S = r2.sim.START, r2.sim.END, sim.S
SEEDS = tuple(r2.SEEDS)
SPAN = (END-START)//S
LAN = r2.tr.WIFI_US
TAIL = r2.PROFILES['tx5-500']
assert SPAN == 7200 and TAIL == 500000 and LAN == 3000


def observe(job):
    directory, lib, seed = job
    free, tx = defaultdict(list), Counter()
    local_starts = set()
    send, local = r2.Controller.send, r2.Controller.local

    def capture(self, i, radio, up, now, width, sf, ends=None):
        before = self.c['rf_tx'], self.c['bus_missed']
        send(self, i, radio, up, now, width, sf, ends)
        a, b = ends[0][0], ends[1][0]
        if a >= 4 or b >= 4 or not START <= now < END:
            return
        assert sf == 9 and width >= parcel(48,48,48)[1]+30000
        if self.m.scenario.broken(a, b, now):
            return
        edge = f'{a}{b}'
        tx[edge] += 1
        if before == (self.c['rf_tx'], self.c['bus_missed']):
            free[edge].append(now-START)

    def booking(self, at, cutoff, radio, site=-1, *args, **kwargs):
        result = local(self, at, cutoff, radio, site, *args, **kwargs)
        if site == 0 and radio and site in self.lan:
            w = self.lan[site]
            local_starts.update(w.starts[:w.n])
        return result

    with patch.object(r2.Controller, 'send', capture), patch.object(r2.Controller, 'local', booking):
        row = sim.run(('home4', 'ten', seed, 'hybrid', lib))
    # Budget a separate quiet gap for data and a durable response. Skip
    # gaps that could occupy any of the five TX / six RX buffers during
    # a native operation, including the 500 ms release stress allowance.
    assert local_starts and len(tx) == 8
    wifi = []
    near = sorted(t-START for t in local_starts)
    j = 0
    for second in range(SPAN):
        start = second*S+250000
        while j < len(near) and near[j]+TAIL+LAN <= start:
            j += 1
        if j == len(near) or near[j] >= start+TAIL+100000:
            wifi.append(start)
    assert wifi
    data = dict(seed=seed, free={edge:sorted(free[edge]) for edge in sorted(tx)}, wifi=wifi)
    with (directory/f'{seed}.json').open('x') as f:
        json.dump(data, f, separators=(',',':'))
    keys = ('seed', 'resident_trace', 'outcomes', 'resident_planned', 'resident_verified',
            'samples', 'landed', 'alarms', 'alarms_done', 'listeners', 'heard', 'peak_queue',
            'site_peak_us', 'tx_peak', 'rx_peak')
    result = {k: row[k] for k in keys}
    for edge in sorted(tx):
        result['up_'+edge] = tx[edge]
        result['free_'+edge] = len(free[edge])
    return dict(**result, wifi_gaps=len(wifi), license='CC BY 4.0, Jonathan Yantis')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    cli.add_argument('--workers', type=int, default=4)
    cli.add_argument('--seeds', type=int, nargs='+', default=SEEDS)
    args = cli.parse_args()
    if not __debug__ or args.workers < 1 or len(set(args.seeds)) != len(args.seeds):
        cli.error('Use unique seeds, positive workers and enable assertions')
    args.output.mkdir()
    with TemporaryDirectory() as tmp, (args.output/'native.csv').open('x',newline='') as f:
        lib = r2.build(tmp)
        with Pool(args.workers, maxtasksperchild=2) as pool:
            for n, row in enumerate(pool.imap(observe, [(args.output,lib,i) for i in args.seeds])):
                if n == 0:
                    writer = csv.DictWriter(f, list(row), lineterminator='\n')
                    writer.writeheader()
                writer.writerow(row)
                f.flush()


if __name__ == '__main__':
    main()
