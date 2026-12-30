#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Validate paired workloads, then pool the four-network roaming experiment."""
import argparse
import csv
from math import ceil
from pathlib import Path
import sys

import loracell_operator as sim


HOLDOUT=tuple(range(91301,91317))
COMPARISON=('compact-pending','compact-room')
LABELS='resident guest peer internal transition busy backbone home_leaf local_branch'.split()
TEXT={'case','level','resident_trace','guest_trace','setup_seconds','license'}


def validate(row,seeds=sim.SEEDS):
    name=row['case']
    case=sim.CASES[name]
    assert row['level']==case.level and row['radios']==28
    assert row['prefixes']==4+16*case.branches
    assert row['visitors']==12*case.cap
    assert row['guest_planned']==row['visitors']*24
    assert row['samples']==sim.population(case)*40 and row['alarms']==384
    assert row['seed'] in seeds and row['license']==sim.LICENSE
    assert all(v>=0 for k,v in row.items() if k not in TEXT)
    for tag in LABELS:
        n,ok,got,ten,minute,partial,complete=(row[tag+'_'+k] for k in
            ('planned','verified','delivered','10','60','proof180','complete'))
        assert ten<=minute<=got<=n and partial<=ok<=got
        assert n%6==0 and 6*complete<=ok<=6*complete+5*(n//6-complete)
    for key in ('planned','verified','delivered','10','60','proof180','complete'):
        assert row['guest_'+key]==row['peer_'+key]+row['internal_'+key]
    assert row['moves']==row['finished']+row['roam_open']
    assert row['moves']+row['skipped']==(240//case.interval*row['visitors'] if case.interval else 0)
    assert row['finished']==len(row['setup_seconds'])
    assert row['interrupted']==sum(v>case.overlap for v in row['setup_seconds'])
    assert row['leaf_us']==sum(row['ext_'+k] for k in ('grant','page','mgmt','relay','down'))
    assert row['status_us']<=row['backhaul_us']<=row['tower_us']
    assert row['border_us']<=row['backhaul_us']
    assert abs(row['feed_control_us']+row['core_control_us']-
               sum(row[k+'_us'] for k in sim.CONTROL))<=2
    assert row['peak_queue']<=256 and row['cache_peak']<=4096
    assert row['replay_peak']<=8
    if case.claims=='filter':
        assert not row['core_control_us'] and not row['exports_received']
    if not case.interval:
        assert not row['binding_hops'] and not row['copy_hops']


def read(filename,holdout=False):
    seeds=HOLDOUT if holdout else sim.SEEDS
    cases={name:{} for name in (COMPARISON if holdout else sim.CASES)}
    offered={}
    with Path(filename).open(newline='') as stream:
        for raw in csv.DictReader(stream):
            row={k:(v if k in TEXT else int(v)) for k,v in raw.items()}
            row['setup_seconds']=list(map(int,row['setup_seconds'].split()))
            validate(row,seeds)
            name,seed=row['case'],row['seed']
            assert seed not in cases[name]
            cases[name][seed]=row
            s=sim.CASES[name]
            for tag,group in [('resident',s.level),('guest',s.cap)]:
                key=tag,s.homes,s.devices,group,seed
                value=row[tag+'_trace']
                assert value==offered.setdefault(key,value),(key,name)
    for name,rows in cases.items():
        assert set(rows)==set(seeds),name
    return cases


def pct(num,den):
    return round(100*num/den,4) if den else ''


def quantile(data,p):
    return sorted(data)[ceil(p*len(data))-1] if data else ''


def pool(case,rows):
    n=len(rows)
    def total(key):
        return sum(r[key] for r in rows)
    def met(r,tag):
        return 100*r[tag+'_verified']>99*r[tag+'_planned']
    def seconds(*fields):
        return round(sum(total(k) for k in fields)/(4*n*1e6),4)
    result=dict(case=case,runs=n,radios=28,residents=sim.population(sim.CASES[case]),visitors=rows[0]['visitors'],prefixes=rows[0]['prefixes'])
    for tag in ['all',*LABELS]:
        tags=('resident','guest') if tag=='all' else (tag,)
        def count(suffix):
            return sum(total(k+'_'+suffix) for k in tags)
        planned=count('planned')
        result[tag+'_planned']=planned
        result[tag+'_verified']=count('verified')
        result[tag+'_per_h']=round(planned/(2*n),2)
        for field in ('verified','delivered','10','60','proof180','complete'):
            result[tag+'_'+field+'_pct']=pct(count(field)*(6 if field=='complete' else 1),planned)
        ratios=[pct(sum(row[k+'_verified'] for k in tags),sum(row[k+'_planned'] for k in tags))
                for row in rows if any(row[k+'_planned'] for k in tags)]
        result[tag+'_min_pct']=min(ratios,default='')
        result[tag+'_pass']=sum(100*sum(r[k+'_verified'] for k in tags)>99*sum(r[k+'_planned'] for k in tags)
                                 for r in rows)
    result['both_pass']=sum(met(r,'resident') and met(r,'guest') for r in rows)
    for num,den in [('heard','listeners'),('landed','samples'),('alarms_done','alarms')]:
        result[num+'_pct']=pct(total(num),total(den))
    durations=[v for r in rows for v in r['setup_seconds']]
    for key in ['moves','finished','skipped','roam_open','stuck','timeouts','interrupted','releases',
                'filtered','exports_received','buffer_full','stale_data','notice_expired','late_control']:
        result[key]=total(key)
    for q in (50,95,99):
        result[f'setup_p{q}_s']=quantile(durations,q/100)
    result['interrupted_pct']=pct(total('interrupted'),len(durations))
    for key in ['access_tx',*(k+'_hops' for k in sim.CONTROL),*(k+'_records' for k in sim.CONTROL),'paths','via']:
        result[key+'_per_h']=round(total(key)/(4*n),3)
    for k in ['binding','routing','claim','copy','access_tower','access_client','reserved','core_control',
              'feed_control','access_base','status','tower','backhaul','border','leaf']:
        result[k+'_s_per_h']=seconds(k+'_us')
    result['direct_s_per_h']=seconds('access_tower_us','access_client_us','core_control_us','feed_control_us')
    for key in ('grant','page','mgmt','relay','down'):
        result['per_leaf_'+key+'_s_per_h']=round(seconds('ext_'+key)/16,4)
    for key in ('cache_peak','peak_queue','replay_peak'):
        result[key]=max(r[key] for r in rows)
    result['license']=sim.LICENSE
    return result


def report(cases):
    return [pool(name,list(rows.values())) for name,rows in cases.items()]


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('trials',type=Path)
    cli.add_argument('--holdout',action='store_true',help='Use the independent two-case check')
    a=cli.parse_args()
    if not __debug__:
        cli.error('Enable assertions')
    results=report(read(a.trials,a.holdout))
    writer=csv.DictWriter(sys.stdout,fieldnames=list(results[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(results)


if __name__=='__main__':
    main()
