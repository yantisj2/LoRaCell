#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original datasets CC BY 4.0.
"""Validate paired outages and pool counts separately by trace set and load."""
import csv
from pathlib import Path
import sys

import loracell_outage as study
import loracell_r2_report as r2

DOCS=r2.DOCS
TRIALS=DOCS/'loracell-outage-seeds.csv'
SUMMARY=DOCS/'loracell-outage.csv'
SETS={'matched':study.r2.SEEDS,'fresh':study.CHECK}
LEVELS={'matched':('plus','ten'),'fresh':('plus','ten','double')}
FINALISTS=('base','slot','hybrid','drain')
STRINGS={'option','profile','home','level','resident_trace','outcomes','license'}
FIXED=('resident_trace resident_planned cut_planned cut_weak_planned cut_alarms cut_weak_alarms '
       'samples listeners alarms weak_n home_leaf_planned cross_n').split()
PEAKS='tx_peak rx_peak peak_queue retry_peak site_peak_us'.split()


def options(group):
    return tuple(study.OPTIONS) if group=='matched' else FINALISTS


def keys():
    for group,seeds in SETS.items():
        for level in LEVELS[group]:
            for option in options(group):
                for seed in seeds:
                    for home in study.r2.sim.CASES:
                        yield level,option,seed,home


def read(files):
    index={}
    for path in files:
        with Path(path).open() as f:
            for x in csv.DictReader(f):
                row={k:(v if k in STRINGS else int(v)) for k,v in x.items()}
                key=tuple(row[k] for k in ('level','option','seed','home'))
                assert key not in index,('duplicate case',key)
                index[key]=row
    return index


def validate(index):
    assert __debug__ and set(SETS['matched']).isdisjoint(SETS['fresh'])
    expected=set(keys())
    assert set(index)==expected,sorted(set(index)^expected)[:4]
    with (DOCS/'loracell-r2-seeds.csv').open() as f:
        prior={(x['level'],int(x['seed']),x['home']):x for x in csv.DictReader(f)
               if x['profile']==study.PROFILE}
    for (level,option,seed,home),x in index.items():
        base=index[level,'base',seed,home]
        if option=='base' and seed in SETS['matched']:
            assert all(str(x[k])==v for k,v in prior[level,seed,home].items()),(level,seed,home)
        assert all(x[k]==base[k] for k in FIXED),(level,option,seed,home)
        assert x['profile']==study.PROFILE and x['license']==study.op.LICENSE
        assert min(v for k,v in x.items() if k not in STRINGS)>=0
        assert x['peak_queue']<=192 and x['retry_peak']<=192 and x['site_peak_us']<=study.H//2
        assert x['tx_peak']<=5 and x['rx_peak']<=6 and x['bus_requests'] and x['failed_tx']
        assert x['resident_10']<=x['resident_60']<=x['resident_planned']
        assert x['cut_weak_proof180']<=x['cut_weak_verified']<=x['weak_arrived']<=x['cut_weak_planned']
        assert x['before_restore']<=x['cut_weak_verified']<=x['cut_verified']<=x['resident_verified']
        assert x['cross_ok']<=x['cross_n']<=x['cut_weak_planned']<=x['cut_planned']
        assert x['cut_weak_verified']+sum(x[k] for k in study.STAGES)==x['cut_weak_planned']
        assert x['tail_success']+x['collisions']<=x['tail_attempts']
        assert x['relocks']<=x['permissions']<=x['map_rx']
        assert x['tail_us']<=400000*x['tail_attempts']
        policy=study.OPTIONS[option]
        assert policy.tail or not x['tail_attempts']
        assert policy.maps or not x['map_rx']
        assert policy.extend or not x['new_maps']
        for k,n in [('heard','listeners'),('landed','samples'),('alarms_done','alarms'),
                    ('cut_weak_alarm_ok','cut_weak_alarms'),('resident_verified','resident_planned')]:
            assert x[k]<=x[n]
    return index


def summarize(index):
    for group,seeds in SETS.items():
        for level in LEVELS[group]:
            for option in options(group):
                rows=[index[level,option,s,h] for s in seeds for h in study.r2.sim.CASES]
                weak=lambda x:x['cut_weak_verified']/x['cut_weak_planned']
                worst=min(rows,key=weak)
                pairs=[(x,index[level,'base',x['seed'],x['home']]) for x in rows]
                out=dict(traces=group,level=level,option=option,runs=len(rows),
                         weak_pass=sum(weak(x)>=.99 for x in rows),
                         network_pass=sum(100*x['resident_verified']>=99*x['resident_planned'] for x in rows),
                         improved=sum(weak(x)>weak(y) for x,y in pairs),
                         worse=sum(weak(x)<weak(y) for x,y in pairs),
                         worst_seed=worst['seed'],worst_home=worst['home'],
                         worst_verified=worst['cut_weak_verified'],worst_planned=worst['cut_weak_planned'])
                for k in rows[0]:
                    if k not in STRINGS and k!='seed':
                        out[k]=(max if k in PEAKS else sum)(x[k] for x in rows)
                out['drops']=sum(out[k+'_drop'] for k in study.r2.tr.NAMES)
                out['dm_h']=round(out['resident_planned']/(2*len(rows)))
                out['license']=study.op.LICENSE
                yield out


def write(rows,f):
    w=None
    for x in rows:
        if w is None:
            w=csv.DictWriter(f,list(x),lineterminator='\n')
            w.writeheader()
        w.writerow(x)


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    data=validate(read(sys.argv[1:] or [TRIALS]))
    if sys.argv[1:]:
        with TRIALS.open('w') as f:
            write((data[k] for k in keys()),f)
    write(summarize(data),sys.stdout)
