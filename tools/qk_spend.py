#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Reproduce paired, zero-added-margin RF spending comparisons."""
import argparse
import csv
import json
from pathlib import Path
import sys

import qk_beats as b
from qk_airplan import PLANS

SEEDS = (1710,1711,83171,83172)
CASES = ('base','crowd','medium','reach','shield','trim','trimShield','short60','shield60')
SETS = {
    'hot':CASES+('reach+dup','short60+dup','short60+3'),
    'wide':CASES,
    'dense':('base','reach','trim','trimShield','short60','shield60'),
}


def settings(workload,label,seed):
    args = ['--paired-shadow','--elastic','quiet','--json','--seed',str(seed)]
    if workload=='dense':
        args += ['--sensors','full']
    else:
        args += ['--start-hour','17','--hours','4']
        if workload=='wide':
            args += ['--talkers','0']
    mode,_,suffix = label.partition('+')
    if mode!='base':
        args += ['--air-plan',mode]
    if suffix=='dup':
        args.append('--repeat-weak')
    elif suffix=='3':
        args += ['--copies','3']
    elif suffix:
        raise ValueError(label)
    return b.arguments(args)


def ceiling_us(label,role):
    """Worst 361 beats, including full pages, admissions and bridge packets."""
    plan = PLANS.get(label.split('+')[0])
    p = b.PHY[role]
    i = b.ROLES.index(role)
    sf = plan.access[i] if plan else p.sf
    fallback = plan.fallback(role) if plan else p.fallback
    grant_sf = plan.grants[i] if plan else p.control
    paired = plan and plan.pack and role=='SR'
    grant = b.q.rf(grant_sf,160 if paired else 128)
    normal = b.q.rf(sf,108 if paired else 64)
    slow = b.q.rf(fallback,108 if paired else 64)
    def parcel(sf,up,index=0):
        return b.q.rf(sf,plan.parcel(up,index) if plan else 216)
    relay = (parcel(7,True)+parcel(7,True,1),parcel(9,False),
             parcel(9,True)+parcel(9,True,1)+parcel(7,False))[i]
    regular = grant+normal*(5 if role=='SR' else 2)+slow+relay
    page = b.q.rf(p.control,(248,192,144)[i])
    admission = b.q.rf(p.control,240)
    displaced = normal if role=='SR' else 0
    extras = [0,page-displaced,admission-displaced]
    return 361*regular+20*sum(extras)+max(extras)


def summary(workload,label,results):
    """Report actual delivered/offered counts and separate trial percentiles."""
    hours = sum(r['settings'][0]['hours'] for r in results)
    def total(key,section='counts'):
        return sum(r[section].get(key,0) for r in results)
    table = dict(workload=workload,plan=label,seeds=' '.join(str(r['settings'][0]['seed']) for r in results),
                 network_hours=hours,peak_site_s=round(max(r['peak_s'] for r in results),3),
                 peak_venue_s=round(max(r['venue_peak_s'] for r in results),3),
                 max_possible_s=max(ceiling_us(label,k) for k in b.ROLES)/b.SECOND,
                 average_site_s=round(sum(total(k+'_us') for k in ('down','grant','relay','page','mgmt'))/24/hours/b.SECOND,3),
                 client_s_per_cell_h=round(total('client_us')/24/hours/b.SECOND,3),
                 sensor_h=round(total('sensor_core')/hours,2),
                 sensor_fresh_pct=b.pct(total('on_time'),total('samples')),
                 complete_hour_pct=b.pct(total('complete_hours'),total('listener_hours')))
    for key in ('venue_pair','weak_private','regional','weak_regional','strong_regional','local','routed','sensor'):
        def metric(r):
            if key in ('weak_regional','strong_regional'):
                return r['coverage']['tiers'][key.split('_')[0]]['regional']
            return r['metrics'][key]
        values = [metric(r) for r in results]
        sent = sum(v['wanted'] for v in values)
        got = sum(v['delivered'] for v in values)
        table[key+'_pct'] = b.pct(got,sent)
        table[key+'_delivered'] = got
        table[key+'_wanted'] = sent
        if key in ('venue_pair','regional','weak_regional'):
            # Five decimal places in each percent recover integer counts
            # without ambiguity for each of these trials.
            assert all(v['wanted']<10000000 for v in values)
            quick = sum(round((v['within_60'] or 0)*v['wanted']/100) for v in values)
            table[key+'_under_60_pct'] = b.pct(quick,sent)
            times = [v['p95'] for v in values if v['p95'] is not None]
            table[key+'_p95_min_s'] = min(times,default=None)
            table[key+'_p95_max_s'] = max(times,default=None)
    for key in ('weak_core','weak_samples','timing_unavailable','grant_unavailable','control_checks'):
        table[key] = total(key,'coverage')
    table['weak_sensor_pct'] = b.pct(table['weak_core'],table['weak_samples'])
    for key in ('regional_posts','regional_cells','collision_attempts','source_overflow',
                'source_expired','double_down','triple_up','down_packets','regional_tx','blind_private',
                'sensor_overwritten','relay_reading_drop','complete_hours','listener_hours'):
        table[key] = total(key)
    table['license'] = 'CC BY 4.0, Jonathan Yantis'
    return table


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('workload',choices=['all',*SETS])
    p.add_argument('--seeds',nargs='+',type=int)
    p.add_argument('--cases',nargs='+')
    p.add_argument('--individual',action='store_true')
    files = p.add_mutually_exclusive_group()
    files.add_argument('--read',type=Path,help='verify and summarize an existing run directory')
    files.add_argument('--save',type=Path,help='create a new directory for JSON reports')
    a = p.parse_args()
    if a.save:
        a.save.mkdir(parents=True,exist_ok=False)
    writer = None
    for name in SETS if a.workload=='all' else [a.workload]:
        for label in a.cases or SETS[name]:
            rows = []
            for seed in a.seeds or (SEEDS if name!='dense' else SEEDS[::2]):
                cfg = settings(name,label,seed)
                filename = f'{name}-{label}-{seed}.json'
                if a.read:
                    result = json.loads((a.read/filename).read_text())
                    if result['settings']!=[vars(cfg)]:
                        p.error('wrong configuration in '+filename)
                else:
                    result = b.result([b.Simulation(cfg).run().summary()])
                    if a.save:
                        (a.save/filename).write_text(json.dumps(result)+'\n')
                for role,peak in result['role_peak_s'].items():
                    assert peak*b.SECOND<=ceiling_us(label,role)+1<=1800*b.SECOND
                rows.append(result)
            for batch in ([[r] for r in rows] if a.individual else [rows]):
                record = summary(name,label,batch)
                if not writer:
                    writer = csv.DictWriter(sys.stdout,fieldnames=list(record))
                    writer.writeheader()
                writer.writerow(record)
                sys.stdout.flush()


if __name__=='__main__':
    main()
