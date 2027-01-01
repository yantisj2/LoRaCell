#!/usr/bin/env python3
# MIT. Original simulation data CC BY 4.0.
"""Validate pairings, pool counts, and retain every plan failure in latency quantiles."""
import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from loracell_windows_run import check, SEEDS

LOADS = ['light','busy','atak','spread']
GRAPHS = ['ring','line','star']
TIMES = ['5','10','30']
FIELDS={'dm':'all_planned','proof':'all_planned','outer':'outer_remote_n',
        'sample':'samples','tak':'tak_n','tak_ack':'tak_n','fix':'fix_n'}

def percentile(hist,denom,q):
    need=math.ceil(denom*q/100)
    for tenth,n in sorted(hist.items()):
        need-=n
        if need<=0:
            return tenth/10
    return None

def combine(rows):
    assert rows
    c=Counter()
    hist=defaultdict(Counter)
    for r in rows:
        assert r['hours']==2 and r['boards']==28
        c.update(r['counts'])
        for key,values in r['hist'].items():
            hist[key].update({int(x):n for x,n in values.items()})
    n=len(rows)
    hours=n*2
    x=dict(workload=rows[0]['workload'],profile=rows[0]['profile'],trials=n,
           scored_hours=hours,airtime_hours=2*hours,clients=rows[0]['clients'])
    for k in ('all_planned','submitted','all_delivered','all_verified','dm10','proof60','outer_remote_n',
              'dialogs','return6','samples','landed','fresh','alarm_n','alarm_done','alarm180',
              'urgent_n','urgent_verified','regional_wanted','regional60','regional_heard',
              'tak_n','tak_desk','tak_ack','tak60','fix_n','fix_desk','viewer_us','fresh60_us','fresh120_us',
              'slots','packed','payload','no_new_tx','outer_tx'):
        x[k]=c[k]
    x.update(blocked=c['all_planned']-c['submitted'],missing_dm=c['all_planned']-c['all_delivered'],
             missing_proof=c['all_planned']-c['all_verified'],missing_samples=c['samples']-c['landed'],
             missing_tak=c['tak_n']-c['tak_ack'],outer_decoded=sum(hist['outer'].values()))
    for key,denom in FIELDS.items():
        for q in (50,95):
            x[key+str(q)+'_s']=percentile(hist[key],c[denom],q) if c[denom] else None
    for key,den in [('all_delivered','all_planned'),('all_verified','all_planned'),('dm10','all_planned'),
                    ('proof60','all_planned'),('fresh','samples'),('landed','samples'),('alarm180','alarm_n'),
                    ('urgent_verified','urgent_n'),('regional60','regional_wanted'),('return6','dialogs'),
                    ('tak_desk','tak_n'),('tak_ack','tak_n'),('tak60','tak_n'),('fix_desk','fix_n'),
                    ('fresh60_us','viewer_us'),('fresh120_us','viewer_us')]:
        x[key+'_pct']=round(100*c[key]/c[den],5) if c[den] else None
    for k in ('all_planned','all_delivered','all_verified','samples','fresh','landed','tak_ack','fix_desk','packed'):
        x[k+'_h']=round(c[k]/hours,3)
    x['slots_per_outer_h']=c['slots']/hours/16
    x['max_msg_min']=round(4*x['slots_per_outer_h']/60,2)
    x['max_readings_min']=round(7*x['slots_per_outer_h']/60,2)
    x['payload_pct']=round(c['payload']*100/(192*c['slots']),4)
    x['q_peak']=max(r['counts']['q_peak'] for r in rows)
    for key in ('tower','client','feed','relay','outer'):
        x[key+'_s_h']=round(c[key+'_us']/(1e6*hours*(1 if key=='outer' else 2)),4)
    x['total_s_h']=round(x['tower_s_h']+x['client_s_h'],4)
    x['dm99_runs']=sum(r['counts']['all_verified']>=.99*r['counts']['all_planned'] for r in rows)
    return x

def save(folder,name,records):
    with (folder/name).open('w',newline='') as f:
        out=csv.DictWriter(f,fieldnames=records[0].keys())
        out.writeheader()
        out.writerows(records)

def read(folder):
    data={}
    for path in sorted((folder/'runs').glob('*.json')):
        r=json.loads(path.read_text())
        k=tuple(r[x] for x in ['workload','profile','graph','seed'])
        assert k not in data
        data[k]=r
    check(data.values())
    return data

def report(folder):
    data=read(folder)
    expected={(l,p,g,s) for l in LOADS for p in TIMES for g in GRAPHS for s in SEEDS}
    expected.update((l,p,'ring',s) for s in SEEDS for l in ('spread','sensors')
                    for p in (TIMES+['30-single'] if l=='sensors' else ['30-single']))
    expected.update((l,'stock','ring',s) for l in ('light','busy','spread') for s in SEEDS)
    assert set(data)==expected, (expected-data.keys(),data.keys()-expected)
    per=[dict(graph=g,seed=s,**combine([r])) for (l,p,g,s),r in data.items()]
    summaries=[]
    for l in LOADS+['sensors']:
        for g in (['ring'] if l=='sensors' else ['all']+GRAPHS):
            choices=list(TIMES)
            if g=='ring' and l in ('spread','sensors'):
                choices.append('30-single')
            if g=='ring' and l in ('light','busy','spread'):
                choices.append('stock')
            for p in choices:
                rows=[data[l,p,graph,s] for graph in (GRAPHS if g=='all' else [g]) for s in SEEDS]
                x=dict(graph=g,**combine(rows))
                summaries.append(x)
    save(folder,'results.csv',summaries)
    save(folder,'per-run.csv',per)
    print(len(data),'runs matched,',len(summaries),'summaries')
    return summaries

if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    report(Path(sys.argv[1]))
