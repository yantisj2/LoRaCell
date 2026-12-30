#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Audit the paired extender sweep and pool numerators before dividing."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import random
import sys

import loracell_idle as sim

DOCS=Path(__file__).resolve().parents[1]/'docs'
KEYS={'home','seed','plan','resident_trace','license'}
MATCHED=('resident_trace resident_planned home_leaf_planned out_n in_n follow_n '
         'local_n weak_n listeners home_listeners samples home_samples alarms '
         'home_alerts weak_alerts').split()
CONTROL=('ext_grant','ext_page','ext_mgmt')
EXTENDERS=len(sim.LEAVES)
HOURS=4
SCORED=(sim.END-sim.START)//sim.H
TOTAL_BEATS=EXTENDERS*HOURS*360
TAGS=('out','in','follow')


def reference(plan):
    return 'quiet-base' if sim.PLANS[plan].quiet else 'base'


def audit(rows):
    with (DOCS/'loracell-operator-seeds.csv').open() as f:
        original={(r['case'],int(r['seed'])):r for r in csv.DictReader(f)}
    index={}
    for row in rows:
        plan,home,seed=row['plan'],row['home'],int(row['seed'])
        key=plan,home,seed
        assert key not in index and row['license']==sim.op.LICENSE,key
        if plan=='base':
            other=original[home,seed]
            assert all(row[k]==other[k] for k in other.keys() & row.keys()),key
        c=Counter({k:int(v) for k,v in row.items() if k not in KEYS})
        assert min(c.values())>=0 and c['warm']+c['silent']<=TOTAL_BEATS
        assert c['leaf_us']==sum(c[k] for k in CONTROL+('ext_relay','ext_down'))
        assert c['rescue_us']<=c['ext_mgmt'] and not c['rescue_us']%sim.MAP
        assert 0<c['leaf_short_us']<=c['leaf_status_us']<=c['ext_relay']
        assert 0<c['network_short_us']<=c['network_status_us']<=c['backhaul_us']
        assert c['cold_n']<=c['out_n'] and c['home_group60']<=c['home_group180']<=c['home_heard']<=c['home_listeners']
        assert c['home_samples']==int(home[-1])*EXTENDERS*SCORED*20
        assert c['weak_alerts']<=c['home_alerts']==EXTENDERS*SCORED*8
        for k,suffix in [('planned','n'),('verified','confirmed'),('10','ten'),('60','minute')]:
            assert c['home_leaf_'+k]==sum(c[tag+'_'+suffix] for tag in TAGS),key
        for tag in sim.CATEGORIES:
            n,ten,thirty,minute,ack,early,done=(c[tag+'_'+k] for k in sim.MEASURES)
            assert ten<=thirty<=minute<=done<=n and early<=ack<=done,key
        index[key]=(row,c)
    expected={(p,h,s) for p in sim.PLANS for h in sim.CASES for s in sim.SEEDS}
    assert set(index)==expected,('missing or extra',sorted(set(index)^expected)[:5])
    for (p,h,s),(row,c) in index.items():
        ref,b=index[reference(p),h,s]
        assert all(row[k]==ref[k] for k in MATCHED),(p,h,s)
        if p=='labels':
            saved=b['ext_grant']-c['ext_grant']
            assert saved>=0 and b['tower_us']-c['tower_us']==saved==b['leaf_us']-c['leaf_us']
            assert {k for k in b if c[k]!=b[k]}<={'label_bytes','ext_grant','tower_us','leaf_us'}
        if sim.PLANS[p].short_status:
            for scope,meters in [('leaf',('leaf_us','ext_relay')),('network',('tower_us','backhaul_us'))]:
                saved=b[scope+'_status_us']-b[scope+'_short_us']
                assert saved>0 and c[scope+'_status_us']==b[scope+'_short_us']
                assert all(b[k]-c[k]==saved for k in meters)
            assert {k for k in b if c[k]!=b[k]}<={
                'network_status_us','leaf_status_us','ext_relay','leaf_us','tower_us','backhaul_us'}
        if p=='quiet-base':
            normal=index['base',h,s][1]
            assert c['resident_planned']-c['home_leaf_planned']==normal['resident_planned']-normal['home_leaf_planned']
            assert 0<c['home_leaf_planned']<normal['home_leaf_planned']
    return {k:v[1] for k,v in index.items()}


def pct(a,b):
    return a*100/b


def management(c):
    return sum(c[k] for k in CONTROL)


def paired_interval(pairs,key,den):
    # Resample whole seeds. Two household sizes with a shared seed stay together.
    rng=random.Random(3673)
    gains=[(c[key]-b[key],c[den]) for c,b in pairs]
    deltas=[]
    for _ in range(2000):
        a,n=zip(*rng.choices(gains,k=len(gains)))
        deltas.append(pct(sum(a),sum(n)))
    deltas.sort()
    return deltas[49],deltas[1949]


def summary(index,plan,home):
    homes=sim.CASES if home=='both' else [home]
    def sample(p,s):
        return sum((index[p,h,s] for h in homes),Counter())
    pairs=[(sample(plan,s),sample(reference(plan),s)) for s in sim.SEEDS]
    c,b=(sum(column,Counter()) for column in zip(*pairs))
    runs=len(pairs)*len(homes)
    network=runs*HOURS*sim.S
    leaf=network*EXTENDERS
    planned=c['home_leaf_planned']
    r=dict(plan=plan,home=home,runs=runs,network_dm_h=c['resident_planned']/(runs*SCORED),
           home_dm_h=planned/(runs*SCORED*EXTENDERS),active_pct=pct(c['warm'],runs*TOTAL_BEATS),
           skipped_pct=pct(c['silent'],runs*TOTAL_BEATS),grant_s=c['ext_grant']/leaf,
           rescue_s=c['rescue_us']/leaf,page_s=c['ext_page']/leaf,other_s=(c['ext_mgmt']-c['rescue_us'])/leaf,
           control_s=management(c)/leaf,saved_s=(management(b)-management(c))/leaf,
           saved_pct=pct(management(b)-management(c),management(b)),tx_s=c['leaf_us']/leaf,
           tx_saved_pct=pct(b['leaf_us']-c['leaf_us'],b['leaf_us']),
           leaf_status_s=c['leaf_status_us']/leaf,
           leaf_status_saved_s=(b['leaf_status_us']-c['leaf_status_us'])/leaf,
           network_status_s=c['network_status_us']/network,
           network_status_saved_s=(b['network_status_us']-c['network_status_us'])/network,
           network_relay_s=c['backhaul_us']/network,network_tx_s=c['tower_us']/network,
           network_verified_pct=pct(c['resident_verified'],c['resident_planned']),
           home_dm=planned,home_verified=c['home_leaf_verified'],
           home_verified_pct=pct(c['home_leaf_verified'],planned),
           complete_pct=pct(6*c['home_leaf_complete'],planned),
           home_10_pct=pct(c['home_leaf_10'],planned),home_60_pct=pct(c['home_leaf_60'],planned),
           home_confirm_180_pct=pct(sum(c[t+'_proof180'] for t in TAGS),planned),
           runs_at_99=sum(100*index[plan,h,s]['home_leaf_verified']>=99*index[plan,h,s]['home_leaf_planned']
                          for h in homes for s in sim.SEEDS))
    for tag in sim.CATEGORIES:
        n=r[tag+'_n']=c[tag+'_n']
        for k,label in [('ten',10),('thirty',30),('minute',60),('confirmed','verified')]:
            r[f'{tag}_{label}_pct']=pct(c[tag+'_'+k],n)
    for k,den in [('out_ten','out_n'),('home_leaf_verified','home_leaf_planned')]:
        r[k+'_low_pp'],r[k+'_high_pp']=paired_interval(pairs,k,den)
    r.update(alerts=c['home_alerts'],lost=c['home_alerts']-c['home_alert_ok'],
             weak_alerts=c['weak_alerts'],weak_lost=c['weak_alerts']-c['weak_alert_ok'],
             sensor_n=c['home_samples'],sensor_pct=pct(c['home_landed'],c['home_samples']),
             listener_n=c['home_listeners'],group60_pct=pct(c['home_group60'],c['home_listeners']),
             group180_pct=pct(c['home_group180'],c['home_listeners']),
             group_pct=pct(c['home_heard'],c['home_listeners']),license=sim.op.LICENSE)
    return {k:round(v,5) if isinstance(v,float) else v for k,v in r.items()}


def report(rows,output):
    index=audit(rows)
    writer=None
    for plan in sim.PLANS:
        for home in (*sim.CASES,'both'):
            row=summary(index,plan,home)
            if writer is None:
                writer=csv.DictWriter(output,list(row),lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('input',type=Path,nargs='?',default=DOCS/'loracell-idle-seeds.csv')
    if not __debug__:
        cli.error('Enable assertions')
    with cli.parse_args().input.open() as f:
        report(csv.DictReader(f),sys.stdout)
