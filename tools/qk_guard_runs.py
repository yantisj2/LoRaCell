#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Paired, conditional-on-readiness network runs for the QK guard experiment."""
import argparse
import csv
import sys

import qk_beats as b
import qk_spend as s


# Data guard (ms), short-range express slots, protected subset.
CASES = ((60,12,4),(30,12,4),(30,24,4),(30,24,8),(20,24,8),(15,24,8),(5,24,8),
         (40,20,6),(35,22,8),(25,28,8),(20,32,8),(15,32,12),(20,30,10))


def scenario(workload,seed,guard,express,protected):
    cfg = s.settings(workload,'shield60',seed)
    cfg.guard_case = [guard,express,protected]
    return b.Simulation(cfg)


def compare(workload,seeds,case):
    guard,express,protected = case
    results = []
    for seed in seeds:
        sim = scenario(workload,seed,*case)
        result = b.result([sim.run().summary()])
        for role,peak in result['role_peak_s'].items():
            # Only uplink counts and guards change. TX ceilings are identical.
            assert peak*b.SECOND<=s.ceiling_us('shield60',role)+1<=1800*b.SECOND
        results.append(result)
    row = s.summary(workload,'shield60',results)
    row['plan'] = 'shield60-variant'
    return dict(guard_ms=guard,express=express,protected=protected,
                close_us=results[0]['frame']['close_us'],**row)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('workload',choices=['wide','hot','dense'])
    p.add_argument('--case',nargs=3,type=int,action='append',metavar=('GUARD_MS','EXPRESS','PROTECTED'))
    p.add_argument('--seeds',nargs='+',type=int,default=s.SEEDS)
    a = p.parse_args()
    writer = None
    for case in a.case or CASES:
        try:
            row = compare(a.workload,a.seeds,case)
        except ValueError as exc:
            p.error(str(exc))
        if writer is None:
            writer = csv.DictWriter(sys.stdout,fieldnames=list(row))
            writer.writeheader()
        writer.writerow(row)
        sys.stdout.flush()


if __name__=='__main__':
    main()
