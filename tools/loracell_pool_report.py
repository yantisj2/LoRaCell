#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Check pairing and summarize the shared access experiments in counts and rates."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path
import sys

import loracell_pool as sim

PANELS = ('main','protect','mixed','scale')
CHECK_SEEDS = tuple(range(71301,71309))
RATES = {
    'area_ten':'area_n', 'bridge_ten':'bridge_n', 'all_ten':'all_planned',
    'all_verified':'all_planned', 'area_proof':'area_n', 'bridge_proof':'bridge_n',
    'return6':'dialogs','venue_weak_ten':'venue_weak_n',
    'regional60':'regional_wanted','regional_heard':'regional_wanted',
    'group_heard':'group_wanted','fresh':'samples','landed':'samples',
    'alarm_done':'alarm_n','urgent_verified':'urgent_n','affected10':'affected',
    'affected_verified':'affected_messages'
}
KEYS = ('radios','clients','target','failure','mixed','catchup')
MATCH = ('all_planned','area_n','bridge_n','regional_wanted','group_wanted','samples',
         'urgent_n','alarm_n','dialogs','affected','venue_weak_n')
SEEDS = Path(__file__).resolve().parents[1]/'docs/loracell-pool-seeds.csv'


def profile(st):
    return (st.radios,st.config.clients,st.rate,int(st.failure),int(st.mixed),int(st.catchup),st.mode)


def read(path):
    with path.open(newline='') as stream:
        for row in csv.DictReader(stream):
            assert row['license']==sim.LICENSE
            yield row


def write(stream,rows):
    writer = csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


def summarize(rows):
    paired = {}
    groups = defaultdict(dict)
    expected = {profile(st) for panel in PANELS for st in sim.cases(panel)}
    for row in rows:
        key = tuple(int(row[k]) for k in KEYS)+(row['policy'],)
        r,clients,target,cut,mixed,catchup,policy = key
        seed = int(row['seed'])
        assert seed not in groups[key] and key in expected
        c = Counter({k:int(row[k]) for k in sim.FIELDS})
        assert c['all_verified']<=c['all_planned']==6*c['dialogs']
        assert c['all_ten']==c['area_ten']+c['bridge_ten']
        assert c['all_verified']==c['area_proof']+c['bridge_proof']
        assert c['access_peak_us']<=1800*sim.S
        assert c['samples']==80*clients and c['alarm_n']==c['urgent_n']==32
        assert c['fresh']<=c['landed']<=c['samples']
        assert c['regional60']<=c['regional_heard']<=c['regional_wanted']
        assert c['group_heard']<=c['group_wanted']
        if cut and policy=='fixed':
            assert not c['affected10']
        c['affected_messages']=6*c['affected']
        match = (r,clients,target,mixed,seed)
        trace = (row['trace'],*(c[x] for x in MATCH))
        assert paired.setdefault(match,trace)==trace,(match,trace)
        groups[key][seed] = c
    assert set(groups)==expected
    checked = {profile(st) for panel in ('protect','check96') for st in sim.cases(panel)}
    for key,group in groups.items():
        seeds = sim.SEEDS+CHECK_SEEDS if key in checked else sim.SEEDS
        assert set(group)==set(seeds),key
    results = []
    for key,runs in sorted(groups.items()):
        c = sum(runs.values(),Counter())
        n = len(runs)
        row = dict(zip((*KEYS,'policy'),key))
        row.update(trials=n,scored_hours=2*n,offered_h=round(c['all_planned']/(2*n),2))
        for k in dict.fromkeys([*RATES.values(),*RATES.keys()]):
            row[k]=c[k]
        for k,den in RATES.items():
            assert 0<=c[k]<=c[den]
            row[k+'_pct']=round(100*c[k]/c[den],5) if c[den] else ''
        row['passes']=sum(100*x['all_verified']>99*x['all_planned'] for x in runs.values())
        if key in checked:
            check = sum((runs[s] for s in CHECK_SEEDS),Counter())
            row['check_confirmation_pct']=round(100*check['all_verified']/check['all_planned'],5)
            row['check_local_pct']=round(100*check['area_ten']/check['area_n'],5)
        else:
            row['check_confirmation_pct']=row['check_local_pct']=''
        row['min_confirm_pct']=round(min(100*x['all_verified']/x['all_planned'] for x in runs.values()),5)
        row['access_peak_s']=round(max(x['access_peak_us'] for x in runs.values())/sim.S,4)
        # Includes the pre-existing nine-beat sensor catch-up path.
        row['off_primary_tx']=c['catchup_tx']
        row['off_primary_s_per_radio_h']=round(c['catchup_air']/(sim.S*4*n*2*key[0]),4)
        reference = groups[(*key[:-1],'fixed')]
        for metric,name in [('area_ten','local'),('bridge_ten','across'),('all_ten','all'),
                            ('all_verified','proof'),('regional60','group'),('landed','sensor')]:
            den = RATES[metric]
            diffs = [100*(x[metric]-reference[s][metric])/x[den] for s,x in runs.items()]
            row[name+'_pp']=round(100*(c[metric]-sum(x[metric] for x in reference.values()))/c[den],5)
            row[name+'_wins']=sum(d>0 for d in diffs)
            row[name+'_min_pp']=round(min(diffs),5)
            row[name+'_max_pp']=round(max(diffs),5)
        row['license']=sim.LICENSE
        results.append(row)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths',nargs='*',type=Path,default=[SEEDS])
    parser.add_argument('--seeds-out',type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    data = [row for path in args.paths for row in read(path)]
    results = summarize(data)
    if args.seeds_out:
        with args.seeds_out.open('w',newline='') as stream:
            write(stream,data)
    write(sys.stdout,results)


if __name__=='__main__':
    main()
