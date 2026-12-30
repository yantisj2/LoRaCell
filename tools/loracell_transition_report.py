#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Audit paired 24-site adoption runs and pool original message counts."""
import argparse
from collections import Counter,defaultdict
import csv
from pathlib import Path
import sys

from loracell_transition import FLOWS,LEVELS,PLANS,S,r2

LABELS=set('home level option profile plan full_trace outcomes resident_trace license'.split())
PEAKS=set('tx_peak rx_peak peak_queue history_peak status_peak max_edge_us'.split())
STABLE='full_trace samples alarms listeners pubs'.split()
PAIR_KEYS=('resident_trace people native_offered cut_planned cut_weak_planned old_listeners '
           'native_listeners old_pubs').split()


def read(paths):
    for path in paths:
        with open(path) as f:
            for row in csv.DictReader(f):
                yield {k:v if k in LABELS else int(v) for k,v in row.items()}


def write(stream,rows):
    rows=list(rows)
    writer=csv.DictWriter(stream,list(rows[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


def order(r):
    return LEVELS.index(r['level']),r['share'],PLANS.index(r['plan']),r['seed']


def offered(r):
    return sum(r[k+'_offered'] for k in FLOWS)+r['incumbent']


def audit(rows):
    match={}
    paired={}
    unique={}
    with (r2.ROOT/'docs/loracell-outage-seeds.csv').open() as f:
        controls={(r['level'],int(r['seed'])):r for r in csv.DictReader(f)
                  if r['home']=='home4' and r['option']=='hybrid'}
    for r in rows:
        assert (r['home'],r['option'],r['profile'])==('home4','hybrid','tx5-0')
        assert not any(v<0 for k,v in r.items() if k not in LABELS)
        key=r['level'],r['seed']
        values=tuple(r[k] for k in STABLE)+(offered(r),)
        assert match.setdefault(key,values)==values
        key2=key+(r['share'],r['plan'].startswith('zones'))
        values=tuple(r[k] for k in PAIR_KEYS)
        assert paired.setdefault(key2,values)==values
        assert order(r) not in unique
        unique[order(r)]=r
        assert r['people']==round(352*r['share']/100)
        assert r['resident_verified']==r['native_verified'] and r['resident_planned']==r['native_offered']
        assert r['native_offered']%6==0 and r['inbound_offered']==r['outbound_offered']
        assert r['samples']==14080 and r['landed']<=r['samples']
        assert r['alarms_done']<=r['alarms'] and r['region60']<=r['heard']<=r['listeners']
        assert r['native_heard']<=r['native_listeners'] and r['old_heard']<=r['old_listeners']
        assert r['tx_peak']<=5 and r['rx_peak']<=6 and r['peak_queue']<=192
        assert r['history_peak']<=(512 if r['plan']=='larger' else 384) and r['status_peak']<=64 and r['notice180']<=r['notice']<=r['asked']
        assert r['old_listeners']+r['native_listeners']==21*r['pubs']
        assert r['gateway_us']<=r['legacy_us'] and r['gw_retry_frames']<=r['gw_frames']<=r['gw_forwarded']
        for k in FLOWS:
            a=[r[k+'_'+s] for s in ('fast','minute','arrived','submitted','offered')]
            assert sorted(a)==a and r[k+'_verified']<=r[k+'_arrived']
        assert r['incumbent']%6==0 and (r['plan']=='phased' or not r['incumbent'])
        if r['share']==0 and r['plan']=='phased':
            assert not r['paired_offered'] and not r['handoff'] and not r['gw_frames']
        if r['plan'].endswith('control'):
            assert not any(r[k] for k in ('entered','handoff','gw_frames','outbound_submitted','inbound_submitted'))
        if r['share']==100:
            assert r['native_offered']==offered(r) and not r['legacy_us'] and not r['gw_frames']
            if key in controls:
                ref=controls[key]
                for k in ('resident_trace','outcomes','tower_us','landed','heard','alarms_done','resident_verified'):
                    assert str(r[k])==ref[k],(key,k)


def midpoints(rows):
    """Keep matched 50% adoption pairs, excluding different gateway policies."""
    return [r for r in rows if r['share']==50 and r['plan'] in ('control','shared')]


def pool(rows):
    return {k:(max if k in PEAKS else sum)(r[k] for r in rows) for k in rows[0] if k not in LABELS}


def rate(num,den):
    return 100*num/den if den else None


def display(value):
    return round(value,4) if value is not None else ''


def protection(nr,sensor,alarms,group,minute,limited):
    issues=[]
    if nr is None: issues.append('no-native')
    elif nr<=99: issues.append('native')
    if sensor<-.25: issues.append('sensor')
    if alarms<-.25: issues.append('alarm')
    if group<-.25: issues.append('group')
    if minute< -2: issues.append('minute')
    if limited: issues.append('admission')
    return issues


def summary(rows):
    audit(rows)
    buckets=defaultdict(list)
    for r in sorted(rows,key=order):
        buckets[r['level'],r['share'],r['plan']].append(r)
    for (level,share,plan),runs in buckets.items():
        if plan.endswith('control'):
            continue
        label='zones-control' if plan=='zones' else 'control'
        match=buckets[level,share,label] if share<100 else runs
        assert [r['seed'] for r in match]==[r['seed'] for r in runs],(level,share,plan)
        c=pool(runs)
        control=pool(match)
        n=len(runs)
        hours=2*n

        def pct(a,b):
            return rate(c[a],c[b])

        def delta(a,b):
            return pct(a,b)-rate(control[a],control[b])

        def combined(suffix,*services):
            return sum(c[k+'_'+suffix] for k in services)

        def hourly(x):
            return round(x/hours,3)

        mixed=('inbound','outbound')
        gw=(*mixed,'paired')
        nr=pct('native_verified','native_offered')
        tries=[rate(r['native_verified'],r['native_offered']) for r in runs if r['native_offered']]
        alarms=delta('alarms_done','alarms')
        sensor=delta('landed','samples')
        group=delta('heard','listeners')
        minute=delta('region60','listeners')
        issues=protection(nr,sensor,alarms,group,minute,c['limited'])
        per_run=[protection(rate(a['native_verified'],a['native_offered']),
                            *[rate(a[num],a[den])-rate(b[num],b[den]) for num,den in
                              [('landed','samples'),('alarms_done','alarms'),('heard','listeners'),('region60','listeners')]],
                            a['limited']) for a,b in zip(runs,match)]
        shared_listeners=c['native_listeners']+c['old_listeners']
        yield dict(level=level,share=share,plan=plan,adopted=runs[0]['people'],runs=n,scored_h=hours,
                   total_h=hourly(offered(c)),native_h=hourly(c['native_offered']),
                   legacy_involved_h=hourly(offered(c)-c['native_offered']),
                   legacy_only_h=hourly(c['direct_offered']+c['paired_offered']+c['incumbent']),
                   incumbent_h=hourly(c['incumbent']),
                   legacy_local_h=hourly(c['direct_offered']),legacy_backbone_h=hourly(c['paired_offered']),
                   inbound_delivered_h=hourly(c['inbound_arrived']),outbound_delivered_h=hourly(c['outbound_arrived']),
                   local_legacy_delivered_h=hourly(c['direct_arrived']),paired_delivered_h=hourly(c['paired_arrived']),
                   mixed_h=hourly(combined('offered',*mixed)),mixed_started_h=hourly(combined('submitted',*mixed)),
                   mixed_delivered_h=hourly(combined('arrived',*mixed)),
                   gateway_planned_h=hourly(combined('offered',*gw)),gateway_started_h=hourly(combined('submitted',*gw)),
                   gateway_delivered_h=hourly(combined('arrived',*gw)),
                   native_pct=display(nr),native_worst=display(min(tries,default=None)),
                   pass_runs=sum(x>99 for x in tries),eligible_runs=len(tries),
                   all_checks_runs=sum(not reasons for reasons in per_run),
                   native_control=display(rate(control['native_verified'],control['native_offered'])),
                   native_10=display(pct('native_fast','native_offered')),
                   weak_pct=display(pct('weak_confirmed','weak_n')),
                   cut_pct=display(pct('cut_verified','cut_planned')),
                   sensors_pct=display(pct('landed','samples')),sensor_delta=display(sensor),
                   alarm_pct=display(pct('alarms_done','alarms')),alarm_delta=display(alarms),
                   region_pct=display(pct('heard','listeners')),region_delta=display(group),
                   region_60=display(pct('region60','listeners')),minute_delta=display(minute),
                   event_60=display(rate(c['old_heard']+c['native_heard'],shared_listeners)),
                   shared_group_h=hourly(c['pubs']),legacy_group_h=hourly(c['old_pubs']),
                   overall_delivered_h=hourly(combined('arrived',*FLOWS)),
                   mixed_10=display(rate(combined('fast',*mixed),combined('offered',*mixed))),
                   mixed_60=display(rate(combined('minute',*mixed),combined('offered',*mixed))),
                   mixed_all=display(rate(combined('arrived',*mixed),combined('offered',*mixed))),
                   mixed_rx=display(rate(combined('arrived',*mixed),combined('submitted',*mixed))),
                   gateway_notice=display(pct('notice180','asked')),gate=' '.join(issues) or 'pass',
                   gateway_tx_s_h=round(c['gateway_us']/(4*n*S),3),legacy_tx_s_h=round(c['legacy_us']/(4*n*S),3),
                   bh_tx_s_h=round(c['backhaul_us']/(4*n*S),3),bh_extra_s_h=round((c['backhaul_us']-control['backhaul_us'])/(4*n*S),3),
                   worst_area_total_s_h=round(c['max_edge_us']/(4*S),3),
                   **{k:c[k] for k in ('native_offered native_verified samples landed alarms alarms_done listeners heard region60 '
                       'old_listeners old_heard native_listeners native_heard asked notice180 limited handoff bus_failed '
                       'history_peak status_peak peak_queue gw_forwarded gw_frames gw_retry_frames').split()},
                   license=runs[0]['license'])



def adoption_chart(rows):
    """Draw the same conversations split by the two participants' home services."""
    data=[r for r in rows if r['level']=='plus' and r['plan']=='shared']
    if [r['share'] for r in data]!=[0,10,25,50,75,90,100]:
        raise ValueError('The figure requires all seven shared plus stages')
    keys=('native_h','mixed_h','legacy_backbone_h','legacy_local_h')
    colors=('#11604d','#226997','#96502d','#dfe7e2')
    parts=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 518" role="img" aria-labelledby="title details">',
           '<title id="title">Messages per hour through the migration</title>',
           '<desc id="details">Native direct messages rise as chat users upgrade. Cross-network demand peaks near half adoption. The two middle colors use the gateway.</desc>',
           '<rect width="960" height="518" fill="#fafbf7"/>',
           '<g font-family="system-ui, sans-serif" font-variant-numeric="tabular-nums">']
    def label(x,y,value,size=14,weight=400,anchor='start',color='#1d332e'):
        parts.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{value}</text>')
    def bar(x,y,w,h,color):
        parts.append(f'<rect x="{x:.2f}" y="{y}" width="{w:.2f}" height="{h}" fill="{color}"/>')
    label(28,40,'Gateway demand peaks halfway through the migration',25,650)
    label(28,68,f"{data[0]['total_h']:,.0f} planned DMs per hour across 24 sites  /  Same users and conversations at every stage",15)
    for i,(x,name) in enumerate(zip([28,194,427,698],['Native only','Legacy ↔ LoRaCell','Legacy via two gateways','Local legacy only'])):
        bar(x,92,14,14,colors[i])
        label(x+21,104,name,14,550)
    label(28,148,'Adopted',13,600)
    label(121,148,'Planned DMs per hour',13,600)
    label(784,148,'Gateway DMs/h',13,600,'end')
    label(930,148,'Native confirmed',13,600,'end')
    for i,r in enumerate(data):
        y=160+42*i
        label(28,y+21,f"{r['share']}%",16,600)
        x=121
        for j,k in enumerate(keys):
            w=538*r[k]/r['total_h']
            if w:
                bar(x,y,w,30,colors[j])
            if w>48:
                label(x+w/2,y+20,f"{r[k]:,.0f}",13,550,'middle','#ffffff' if j<3 else '#1d332e')
            x+=w
        label(784,y+21,f"{r['gateway_planned_h']:,.0f}",16,700 if i==3 else 500,'end')
        label(930,y+21,f"{r['native_pct']:.2f}%" if r['native_pct']!='' else '—',16,500,'end')
    label(28,475,'Gateway demand counts the two middle segments. A cross-area legacy DM counts once.',14)
    label(28,498,'Native confirmation is pooled by the one-hour conversation deadline. All values are simulated.',14)
    parts.append('</g></svg>')
    return '\n'.join(parts)+'\n'


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('paths',nargs='+')
    cli.add_argument('--combined')
    cli.add_argument('--midpoints',action='store_true',help='Pool only the shared and control runs at 50%% across files')
    cli.add_argument('--chart')
    a=cli.parse_args()
    if not __debug__:
        cli.error('Enable assertions')
    rows=sorted(read(a.paths),key=order)
    if a.midpoints:
        rows=midpoints(rows)
        if not rows or a.chart:
            cli.error('The midpoint report needs 50% runs and cannot draw the full migration')
    result=list(summary(rows))
    if a.combined:
        with open(a.combined,'w',newline='') as f:
            write(f,rows)
    if a.chart:
        Path(a.chart).write_text(adoption_chart(result))
    write(sys.stdout,result)
