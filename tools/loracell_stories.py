#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived simulation data CC BY 4.0.
"""Matched migration scenarios for the offline LoraCell comparison site."""
import argparse
from multiprocessing import Pool
from pathlib import Path

import loracell_active as active
from loracell_active import lc, pipe, t
from loracell_overlap import Overlap
import json

GRAPHS=('star','line','ring')
LEVELS=(('field','split'),('solo','one'),('event','town'))


def scenarios():
    for graph in GRAPHS:
        for load,plan in LEVELS:
            # Use a Pipeline descriptor for the shared statistics only.
            # Dispatch the LoraCell radio simulation through active.job.
            yield pipe.Run('busy2',load,plan,graph)
            for mode in ('us','mediumfast','longfast'):
                yield pipe.mesh.Profile(mode,load,graph)


def job(args):
    run,seed,cache=args
    if isinstance(run,pipe.Run):
        return active.job((active.Run(**vars(run)),seed,cache))
    if cache:
        path=cache/('overlap2-'+'-'.join(map(str,(*vars(run).values(),seed)))+'.json')
        if path.exists():
            row=json.loads(path.read_text())
            assert row['run']==vars(run) and row['seed']==seed
            return row
    peer=Overlap(run,seed)
    peer.run()
    row=dict(run=vars(run),case=vars(run.case()),seed=seed,c=pipe.score(peer.m,peer))
    if cache:
        with path.open('x') as f:
            json.dump(row,f)
    return row


def report(runs,results,seeds,per_seed):
    populations={}
    publications={}
    for run in runs:
        group=[next(results) for _ in seeds]
        assert [r['seed'] for r in group]==list(seeds)
        for r in group:
            c=r['c']
            cohort=tuple(c[k] for k in ('all_planned','lag_local_n','lag_remote_n','clients',
                                        'samples','group_wanted','regional_wanted','alarm_n','urgent_n'))
            assert populations.setdefault((run.load,r['seed']),cohort)==cohort
            # The shared tier fixture publishes once to the group. Mesh
            # counters track recipient copies, so keep the fixture's post count.
            if 'publications' in c:
                assert publications.setdefault((run.load,r['seed']),c['publications'])==c['publications']
        for subset in ([[r] for r in group] if per_seed else [group]):
            row=pipe.aggregate(run,subset)
            row['group_posts']=sum(publications[run.load,r['seed']] for r in subset)
            # One quarter of every site's clients subscribe, including the sender.
            assert row['clients']==416 and row['regional_wanted']%103==0
            row['regional_posts']=row['regional_wanted']//103
            row['receipts_per_submitted_pct']=t.b.pct(row['all_verified'],row['submitted'])
            for key in ('regional_relays','no_progress','later_rx','listener_dupes','relay_dupes',
                        'cancelled','upgrade','echo_stop','duplicate_dm','duplicate_ack','other_direct_rx'):
                row[key]=None if isinstance(run,pipe.Run) else sum(r['c'].get(key,0) for r in subset)
            yield row


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--per-seed',action='store_true')
    p.add_argument('--seeds',type=int,nargs='+',default=lc.SEEDS)
    p.add_argument('--cache',type=Path,help='fresh directory or same-version study cache')
    args=p.parse_args()
    if not __debug__ or args.workers<1 or len(set(args.seeds))!=len(args.seeds):
        p.error('use assertions, distinct seeds and positive worker count')
    if args.cache:
        args.cache.mkdir(exist_ok=True,parents=True)
    runs=list(scenarios())
    jobs=[(r,s,args.cache) for r in runs for s in args.seeds]
    if args.workers==1:
        t.sp.sb.idle.write(report(runs,map(job,jobs),args.seeds,args.per_seed))
    else:
        with Pool(args.workers,maxtasksperchild=8) as pool:
            t.sp.sb.idle.write(report(runs,pool.imap(job,jobs,chunksize=1),args.seeds,args.per_seed))


if __name__=='__main__':
    main()
