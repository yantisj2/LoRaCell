#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Matched five-second load trials. All four native alert hubs explicitly authorized."""
import argparse
from collections import Counter
import csv
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_qos as q
import loracell_pilot as pilot
from loracell_balanced import policy
from loracell_muni_tak import Swift

w = q.w
SEEDS = (61305,61319,61330,61342)
GRAPH = ('ring','line','star')
ARMS = ('reference','early','local','default','regional')
LEVELS = ('eighth','plus','double','triple')
EXTRA = ('local_n local_ten local_verified remote_n remote_ten remote_verified '
         'alert_sources alert_all alert_wanted alert_60 alert_received state_0 state_1 '
         'state_2 state_3 busy_visitor busy_local busy_remote local_win remote_win dl_urgent_drop dl_drop dl_peak shed_repeat').split()
FIELDS = ('all_planned dm10 all_verified proof60 urgent_n urgent_verified alarm_n alarm180 '
          'samples landed fresh regional_wanted regional60 regional_heard peak_us q_peak slots').split()


def trial(job):
    level,graph,seed,arm = job
    assert pilot.profile(pilot.DEFAULT)['atak']=='off' and pilot.FIXED_POLICY=='idle'
    cfg = q.Policy(tuple(w.t.HUBS),{'local':0,'regional':40}.get(arm,20),
                   arm!='reference',arm=='early')
    with q.service(cfg),policy('idle'),patch.object(w.shared,'GroupCustody',Swift),patch.dict(w.LOAD,{level:level}):
        record = w.trial((level,'5',graph,seed))
    c = Counter(record['counts'])
    c.update(record['qos'])
    for k,z in (('n','all_planned'),('ten','dm10'),('verified','all_verified')):
        assert c['local_'+k]+c['remote_'+k]==c[z]
    assert c['slots']==23040 and c['alert_wanted']==1152
    assert 0<=c['alert_all']<=c['alarm180']<=c['alert_sources']==384
    assert c['alert_60']<=c['alert_received']<=3*c['alarm180']
    assert c['peak_us']<=1800*w.S and c['q_peak']<=192
    return dict(level=level,graph=graph,seed=seed,arm=arm,hours=2,share=cfg.share,
                **{k:record[k] for k in ('trace','groups_trace','priority_trace')},
                **{k:c[k] for k in FIELDS+EXTRA})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--seeds',type=int,nargs='+',default=SEEDS)
    p.add_argument('--graphs',choices=GRAPH,nargs='+',default=GRAPH)
    p.add_argument('--levels',choices=LEVELS,nargs='+',default=LEVELS)
    p.add_argument('--arms',choices=ARMS,nargs='+',default=['reference','default'])
    args = p.parse_args()
    if not __debug__ or args.workers<1:
        p.error('Enable assertions and use a positive worker count')
    jobs = list(product(args.levels,args.graphs,args.seeds,args.arms))
    assert len(set(jobs))==len(jobs)
    paired = {}
    with args.out.open('x',newline='') as stream, Pool(args.workers) as pool:
        for j,r in enumerate(pool.imap(trial,jobs)):
            ident = r['level'],r['graph'],r['seed']
            sig = tuple(r[k] for k in ('trace','groups_trace','priority_trace','all_planned','regional_wanted','alarm_n'))
            assert paired.setdefault(ident,sig)==sig
            if not j:
                writer = csv.DictWriter(stream,fieldnames=r,lineterminator='\n')
                writer.writeheader()
            writer.writerow(r)
            stream.flush()
            print(j+1,*ident,r['arm'],r['local_ten'],r['alert_all'],r['alert_received'],flush=True)


if __name__=='__main__':
    main()
