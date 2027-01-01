#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Exercise the default congestion policy on the two-network corridor."""
import argparse
import csv
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_mobile_sweep as drive
import loracell_qos as q

ads = drive.ads


class Visitors(q.Managed,ads.Fleet):
    pass


def trial(job):
    seed,traffic = job
    c = ads.Trial(seed,'park','three',120,cap=16,mode='guard',interval=10,traffic=traffic)
    base = q.w.Queue.put
    def put(queue,item,counts):
        return q.bounded(queue,item,counts,base)
    def measure(m,name,seed):
        r = ads.measure(m,name,seed)
        r.update({k:m.qcounts[k] for k in ('visitor_defer','busy_visitor','busy_remote',
                                          'busy_local','state_1','state_2','state_3')})
        return r
    with patch.object(q.w.Queue,'put',put):
        return drive.h.run(c,Visitors,measure)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--workers',type=int,default=1)
    args = p.parse_args()
    if not __debug__ or args.workers<1:
        p.error('Enable assertions and use a positive worker count')
    with (drive.ROOT/'capacity-ads.csv').open() as stream:
        ref = {drive.identify(r):r for r in csv.DictReader(stream)}
    jobs = list(product(drive.HELD,('mixed','express','platoon')))
    with Pool(args.workers) as pool,args.out.open('x',newline='') as f:
        for j,row in enumerate(pool.imap(trial,jobs)):
            before = ref[drive.identify(row)]
            for k in ('service_s','control_s','profile_sha256','guest_trace','resident_trace',
                      'guest_planned','resident_planned','listeners','alarms','samples'):
                assert str(row[k])==before[k],k
            if not j:
                writer=csv.DictWriter(f,fieldnames=row,lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)
            f.flush()
            print(j+1,row['guest_verified'],row['resident_verified'],flush=True)


if __name__=='__main__':
    main()
