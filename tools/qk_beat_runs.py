#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Controlled comparisons for the offline beat simulator. JSON Lines output."""
import argparse
import csv
import json
from pathlib import Path
import sys

import qk_beats as b

COVERAGE = {
    'terrain':'--rf terrain',
    'protect':'--rf protected',
    'balance':'--rf balanced',
    'loan':'--borrow',
    'rx6':'--borrow --rx-db 6',
    'raw6':'--rf terrain --margin-db 6',
    'fixed6':'--margin-db 6',
    'both6':'--borrow --margin-db 6',
    'three6':'--borrow --margin-db 6 --copies 3',
    'deep6':'--borrow --margin-db 6 --storm-db 12',
    'four6':'--borrow --margin-db 6 --loan-epochs 4',
    'high6':'--borrow --margin-db 6 --sensors full',
    'only6':'--borrow --margin-db 6 --sensors only',
    'field':'--elastic quiet',
    'plan':'--elastic quiet --margin-db 6',
    'dense':'--elastic quiet --margin-db 6 --sensors full',
    'blocked':'--elastic quiet --margin-db 6 --persistence .5',
}
PULSE = {k:'--hours 4 --start-hour 17 --borrow --margin-db 6 '+v for k,v in {
    'pulse':'','shared':'--policy shared','unleased':'--lease 0','short':'--lease 2',
    'slow':'--service 2','long':'--service 3','pulse3':'--copies 3',
    'faded':'--storm-db 12','wide':'--talkers 0','rapid':'--repair rapid'}.items()}
STRESS = {**{k:PULSE[k] for k in ('pulse','unleased','short','slow','shared','wide')},
          **{k:PULSE['pulse']+v for k,v in {
              'hot':'--elastic quiet', 'hotbatch':'--elastic batch',
              'wideopen':'--talkers 0 --elastic quiet','widebatch':'--talkers 0 --elastic batch',
              'edge':'--edge-leases --elastic quiet',
              'stronger':'--elastic quiet --margin-db 9'}.items()}}
LEGACY = {'legacy':'--rf flat --talkers 0', 'active':'--rf flat',
          'vary':'--rf flat --diversity .7', 'clear':'--rf flat --persistence 0'}
SUITES = dict(coverage=COVERAGE,pulse=PULSE,legacy=LEGACY,stress=STRESS)


def row(name,r):
    s,m,c = r['counts'],r['metrics'],r['coverage']
    a = r['settings'][0]
    out = dict(case=name,seed=a['seed'],hours=a['hours'],start_hour=a['start_hour'],
               peak_site_s=r['peak_s'],complete=s.get('complete_hours',0),
               listener_hours=s.get('listener_hours',0),gap_free_pct=r['listener_hours_pct'],
               regional_cells=s.get('regional_cells',0),regional_posts=s.get('regional_posts',0),
               before_180s=m['sensor']['before_180s'],sensor_h=m['sensor']['per_hour'],
               edge_core=s.get('overlap_edge_core',0),edge_samples=s.get('overlap_edge_samples',0))
    for key in ('leases','leased_uploads','collision_attempts','source_overflow','gap_tx',
                'repairs','packed','protected_up','protected_down','offered_loans','used_loans',
                'sensor_overwritten','on_time','parcel_loss','parcels','relay_reading_drop',
                'batch_loans','expanded_beats','edge_grants_used'):
        out[key] = s.get(key,0)
    for key,val in r['s_per_site_h'].items():
        out[key+'_s'] = val
    for key in ('weak_users','middle_users','strong_users','eligible','moved',
                'initial_margin_below_zero','final_margin_below_zero'):
        out[key] = c.get(key,0)
    for key in ('local','routed','regional','event','weather','sensor','venue_pair',
                'overlap_local','overlap_regional','leased','open','weak','middle','strong'):
        if key in ('weak','middle','strong'):
            value = c.get('tiers',{}).get(key,{}).get('regional',{})
            for field in ('core','samples'):
                out[key+'_'+field] = c.get(key+'_'+field,0)
        else:
            value = m[key]
        for field in ('wanted','delivered','pct','p50','p95','p99','within_30','within_60'):
            out[key+'_'+field] = value.get(field)
    out['license'] = 'CC BY 4.0, Jonathan Yantis'
    return out


def pooled(name,records):
    """Pool counts, keeping trial-specific latency quantiles separate."""
    def total(key):
        return sum(r.get(key) or 0 for r in records)
    data = dict(case=name,trials=len(records),hours=total('hours'),
                complete_hours_pct=b.pct(total('complete'),total('listener_hours')),
                core_samples_h=round(total('sensor_delivered')/total('hours'),2),
                peak_site_s=max(r['peak_site_s'] for r in records))
    for key in ('local','routed','regional','weak','strong','sensor','venue_pair'):
        n = total(key+'_wanted')
        values = [r[key+'_p95'] for r in records if r[key+'_p95'] is not None]
        data[key+'_pct'] = b.pct(total(key+'_delivered'),n)
        data[key+'_p95_min_s'] = min(values,default=None)
        data[key+'_p95_max_s'] = max(values,default=None)
        # Input percentages are rounded at five decimals. Trial denominators
        # are below one million, so the original integer count is recoverable.
        if key in ('regional','venue_pair'):
            hits = sum(round((r[key+'_within_60'] or 0)*r[key+'_wanted']/100) for r in records)
            data[key+'_within_60_pct'] = b.pct(hits,n)
    data['license'] = records[0]['license']
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('suite',choices=[*SUITES,'all'])
    p.add_argument('--seeds',type=int,nargs='+',default=[1710,83171])
    p.add_argument('--cases',nargs='+')
    outputs = p.add_mutually_exclusive_group()
    outputs.add_argument('--csv',action='store_true')
    outputs.add_argument('--summary',action='store_true',help='one pooled CSV row per case')
    p.add_argument('--read',type=Path,help='summarize existing NAME-SEED.json reports')
    a = p.parse_args()
    cases = {k:v for suite,d in SUITES.items() if a.suite in ('all',suite) for k,v in d.items()}
    if a.cases and not set(a.cases)<=cases.keys():
        p.error('unknown case for suite')
    writer = None
    for name in a.cases or cases:
        records = []
        for seed in a.seeds:
            cfg = b.arguments(cases[name].split()+['--seed',str(seed),'--json'])
            if a.read:
                r = json.loads((a.read/f'{name}-{seed}.json').read_text())
                # The two optional policies were added after baseline runs.
                actual = dict(elastic='off',edge_leases=False)
                actual.update(r['settings'][0])
                if len(r['settings'])!=1 or actual!=vars(cfg):
                    p.error('unexpected settings for '+name)
            else:
                r = b.result([b.Simulation(cfg).run().summary()])
            if a.csv or a.summary:
                record = row(name,r)
                if a.summary:
                    records.append(record)
                    if len(records)<len(a.seeds):
                        continue
                    record = pooled(name,records)
                if writer is None:
                    writer = csv.DictWriter(sys.stdout,fieldnames=list(record))
                    writer.writeheader()
                writer.writerow(record)
            else:
                print(json.dumps(dict(case=name,**r),separators=(',',':')),flush=True)


if __name__=='__main__':
    main()
