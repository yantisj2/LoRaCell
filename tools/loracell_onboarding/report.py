# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulated data CC BY 4.0.
"""Pooled ratios, all attempted enrollments, matched whole-seed comparisons."""
from collections import defaultdict
from math import ceil
from pathlib import Path
from random import Random
import csv
ROOT=Path(__file__).resolve().parent
if not (ROOT/'runs.csv').is_file():ROOT=ROOT.parents[1]/'docs/loracell-onboarding'
def read(name):
    with (ROOT/name).open() as f:return list(csv.DictReader(f))
def save(name,out):
    with (ROOT/name).open('w') as f:
        w=csv.DictWriter(f,list(out[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(out)
def percentile(values,p):
    return sorted(values)[ceil(len(values)*p)-1] if values else ''
def sumcol(rows,k):
    return sum(float(r[k]) for r in rows)
def rate(rows,k,d):
    return 100*sumcol(rows,k)/sumcol(rows,d)
def val(x):return round(x,5)
metrics={
    'planned':('all_proof','all_n'),'delivered10':('all_10','all_n'),
    'cut_planned':('opened_proof','opened_n'),'cut_fast':('opened_10','opened_n'),
    'cut_submitted':('sent_proof','sent_n'),'cut_live':('sent_live','sent_n'),
    'sensors':('landed','samples'),'alarm':('alarms_done','alarms'),
    'regional':('heard','listeners'),'regional60':('region60','listeners'),
    'event60':('event_ok','event_n'),
    'cut_sensors':('cut_landed','cut_samples'),'cut_alarm':('cut_alarm_ok','cut_alarms'),
    'cut_regional':('cut_heard','cut_listeners'),'cut_regional60':('cut_region60','cut_listeners'),
    'cut_event60':('cut_event_ok','cut_event_n'),
    'cut_weak':('cut_weak_verified','cut_weak_planned'),
    'hub':('hub_ok','hub_n'),'town':('town_ok','town_n'),'rest':('outside_ok','outside_n'),
    'hub_sensor':('hub_landed','hub_samples'),'town_sensor':('town_landed','town_samples'),
    'hub_group':('hub_heard','hub_listeners'),'town_group':('town_heard','town_listeners')}
def summary(arm,rows,group):
    n=len(rows)
    c=dict(panel=group,arm=arm,runs=n,planned_h=val(sumcol(rows,'all_n')/(2*n)))
    for label,(num,den) in metrics.items():
        assert all(0<=int(r[num])<=int(r[den]) for r in rows)
        c[label+'_pct']=val(rate(rows,num,den)) if sumcol(rows,den) else ''
        c[label+'_num']=int(sumcol(rows,num))
        c[label+'_den']=int(sumcol(rows,den))
    c['below99']=sum(rate([r],'opened_proof','opened_n')<99 for r in rows)
    c['worst_pct']=val(min(rate([r],'opened_proof','opened_n') for r in rows))
    for kind in ('boot','new','renew'):
        wait=sorted(int(x) for r in rows for x in r[kind+'_waits'].split())
        total=int(sumcol(rows,kind+'_n'))
        assert len(wait)==int(sumcol(rows,kind+'_done'))<=int(sumcol(rows,kind+'_commit'))<=total
        c[kind+'_requested']=total
        c[kind+'_done']=len(wait)
        for dt in (80,180,900,3600):c[kind+'_'+str(dt)]=sum(w<=dt for w in wait)
        for p in (.5,.95,1.):
            # Unfinished requests are right censored. Never silently take
            # percentiles of the successes only.
            c[kind+'_p'+str(round(100*p))+'_s']=wait[ceil(total*p)-1] if total and ceil(total*p)<=len(wait) else ''
    for k in ('tower_us','join_us','signal_us','reply_us','ul_us','attempts','colliders'):
        c[k+'_mean']=val(sumcol(rows,k)/n)
    c['admission_s']=val(sum(sumcol(rows,k) for k in ('join_us','signal_us','reply_us','ul_us'))/1e6/n)
    for k in ('peak_queue','site_peak_us','table_peak','roster_peak'):c[k]=max(int(r[k]) for r in rows)
    assert c['peak_queue']<=192 and c['site_peak_us']<=1800000000 and c['table_peak']<=8
    return c

def comparison(arm,rows,refs):
    out=[]
    assert [x['seed'] for x in rows]==[x['seed'] for x in refs]
    rng=Random(20261230)
    n=len(rows)
    keys=('cut_planned','cut_submitted','cut_sensors','cut_alarm','cut_regional','cut_regional60','cut_event60','hub','town')
    for k in keys:
        x,y=metrics[k]
        vals=[tuple(int(r[c]) for r in pair for c in (x,y)) for pair in zip(rows,refs)]
        def delta(sample):
            a,b,c,d=map(sum,zip(*sample))
            if b and d:return 100*(a/b-c/d)
        diffs=[d for _ in range(2000) if (d:=delta(rng.choices(vals,k=n))) is not None]
        out.append(dict(arm=arm,runs=n,metric=k,delta_points=val(delta(vals)),
                        lo95=val(percentile(diffs,.025)),hi95=val(percentile(diffs,.975))))
    return out

def main():
    rows=read('runs.csv')
    seeds=sorted({int(r['seed']) for r in rows})
    assert len(seeds)==24
    refs={r['seed']:r for r in rows if r['variant']=='base'}
    arms=defaultdict(list)
    for r in rows:
        for k in 'all_n region_n opened_n full_trace resident_trace samples alarms listeners event_n cut_samples cut_listeners cut_alarms'.split():
            assert r[k]==refs[r['seed']][k],(k,r['seed'],r['variant'])
        arms[r['variant']].append(r)
    assert len(arms)==29 and len(rows)==468
    pairs=[]
    out=[]
    for k,values in sorted(arms.items()):
        n=len(values)
        assert n==(24 if k in ('base','daily') or k.startswith('safe_') else 12)
        assert [int(r['seed']) for r in values]==seeds[:n]
        out.append(summary(k,values,'pooled'))
        if n==24:
            out.extend([summary(k,values[:12],'pilot'),summary(k,values[12:],'fresh')])
        if k!='base':pairs.extend(comparison(k,values,[refs[r['seed']] for r in values]))
    save('summary.csv',out)
    save('paired.csv',pairs)
    cal=read('month.csv')
    out=[]
    for policy in ('early','cut','last'):
        rows=[r for r in cal if r['policy']==policy]
        assert len(rows)==32 and len(set(r['seed'] for r in rows))==32
        waits=[int(t) for r in rows for t in r['waits'].split()]
        assert len(waits)==sumcol(rows,'done')
        out.append(dict(policy=policy,n=int(sumcol(rows,'n')),done=len(waits),expired=int(sumcol(rows,'expired')),
                        weak=int(sumcol(rows,'weak')),weak_expired=int(sumcol(rows,'weak_expired')),
                        peak_due_per_hour=max(int(r['busiest_hour']) for r in rows),
                        seconds_month=val(sumcol(rows,'control_us')/32e6),
                        waits_p50_success=percentile(waits,.5),waits_p95_success=percentile(waits,.95),
                        max_wait_success=max(waits)))
    save('calendar.csv',out)

if __name__=='__main__':main()
