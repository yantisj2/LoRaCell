#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Results CC BY 4.0.
"""Check paired admissions and receipts and aggregate by whole network run."""
import argparse
import csv
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'loracell_cold'))
import summarize_cold as base

base.METRICS.update({
    **{'t'+str(t):('first_'+str(t),'pending_n') for t in (60,120,150,240,300,600)},
    'blocked':('blocked_any','pending_n'),
    'released180':('returned180','returned'),
    'weak180':('weak180','weak_n_pre'),
    'at_recipient':('recovered_data','pending_n'),
    'early10':('early_new_10','early_new'),
    'early180':('early_new_180','early_new'),
    'early_verified':('early_new_proof','early_new'),
    'early_critical':('early_alarm_ok','early_alarm'),
    'early_routine':('early_sensor_ok','early_sensor'),
    'incident10':('sent_10','sent_n'),
    'incident180':('sent_180','sent_n'),
    'planned10':('opened_10','opened_n'),
    'planned180':('cut_proof180','opened_n'),
})

def read(data,reference):
    with reference.open() as f:
        control={(r['panel'],r['seed']):r for r in csv.DictReader(f)
                 if r['policy']=='probe_slot_late_catch'}
    with (data/'runs.csv').open() as f:
        rows=list(csv.DictReader(f))
    panels=base.defaultdict(dict)
    for row in rows:
        panel,seed,mode=row['panel'],row['seed'],row['mode']
        ref=control[panel,seed]
        common='full_trace resident_trace opened_n all_n cut_weak_planned cut_samples cut_alarms cut_listeners cut_event_n boot_n new_n pending_n exposed_n accepted_n waiting_data_n waiting_proof_n drop_access drop_links drop_custody'
        for k in ref.keys()-{'policy'} if mode=='baseline' else common.split():
            assert row[k]==ref[k],(panel,mode,seed,k,row[k],ref[k])
        assert int(row['cut_event_n'])%22==0
        row['event_people']=str(int(row['cut_event_n'])//22*21)
        assert int(row['cut_event_ok'])<=int(row['event_people'])
        assert int(row['hot_hits'])<=int(row['hot_attempts'])<=int(row['hot_count'])
        assert int(row['blocked_any'])+int(row['pending_180'])<=int(row['pending_n'])
        ks='first_60 first_120 first_150 pending_180 first_240 first_300 first_600 pending_ok pending_n'.split()
        assert all(int(row[i])<=int(row[j]) for i,j in zip(ks,ks[1:]))
        for cohort in ('pooled','additional' if int(seed)>=61441 else 'initial'):
            group=panels[panel,cohort,mode]
            assert int(seed) not in group
            group[int(seed)]=row
    return panels

def contrasts(panels):
    for (site,cohort,policy),group in sorted(panels.items()):
        if cohort!='pooled' or policy=='baseline':continue
        control=panels[site,cohort,'baseline']
        seeds=sorted(group)
        if len(seeds)<8:continue
        rng=base.Random(69121)
        draws=[rng.choices(range(len(seeds)),k=len(seeds)) for _ in range(2000)]
        for metric,(num,den) in base.METRICS.items():
            if any(int(d[k][den])==0 for k in seeds for d in (control,group)):continue
            pairs=[(int(group[k][num]),int(group[k][den]),int(control[k][num]),int(control[k][den])) for k in seeds]
            def delta(index):
                a,b,c,d=map(sum,zip(*(pairs[i] for i in index)))
                return 100*(a/b-c/d)
            values=sorted(delta(x) for x in draws)
            yield dict(panel=site,policy=policy,runs=len(seeds),metric=metric,
                       points=round(delta(range(len(seeds))),4),
                       low=round(values[49],4),high=round(values[1949],4))

if __name__=='__main__':
    root=Path(__file__).resolve().parents[2]
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--data',type=Path,default=root/'docs/loracell-stagger')
    cli.add_argument('--reference',type=Path,default=root/'docs/loracell-cold/runs.csv')
    cli.add_argument('--write',action='store_true')
    args=cli.parse_args()
    assert __debug__
    panels=read(args.data,args.reference)
    for name,fn in [('summary',base.summarize),('paired',contrasts)]:
        file=args.data/(name+'.csv')
        result=base.render(fn(panels))
        if args.write:file.write_text(result)
        else:assert file.read_text()==result,name
    print('Checked',sum(len(v) for k,v in panels.items() if k[1]=='pooled'),'trials')
