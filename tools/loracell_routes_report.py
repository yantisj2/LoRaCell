#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Validate the complete paired regional routing sweep and pool counts."""
from argparse import ArgumentParser
import csv
from pathlib import Path
import sys

import loracell_routes as sim


SETS={'study':sim.rec.MATCHED,'fresh':sim.FRESH,'all':sim.rec.MATCHED+sim.FRESH}
LAYOUTS=(24,28)


def control(name):
    s=sim.CASES[name]
    if s.replay:
        return 'replay-closed'
    return 'mesh-closed' if s.graph=='mesh' else 'closed'


def read(path):
    rows={}
    trace={}
    with Path(path).open(newline='') as stream:
        for row in csv.DictReader(stream):
            for k in ('radios','seed','hours','requested','admitted',*sim.COLUMNS):
                row[k]=int(row[k])
                assert row[k]>=0
            name,n,seed=row['case'],row['radios'],row['seed']
            s=sim.CASES[name]
            key=name,n,seed
            assert key not in rows and row['graph']==s.graph and row['hours']==2
            assert row['population'] in ('study','fresh') and seed in SETS[row['population']]
            assert row['requested']==(0 if not s.cap else 48 if s.cap<=4 else 96)
            assert row['admitted']==s.cap*sum(bool(s.path(sim.t.PARENT[i])) for i in sim.SITES)
            assert row['guest_planned']==24*row['admitted']
            assert row['guest_planned']-row['guest_verified']==sum(row[k] for k in sim.STAGES)
            for k in ('n','verified','minute'):
                total=sum(row['host'+str(h)+'_'+k] for h in range(3))
                assert total==row[{'n':'guest_planned','verified':'guest_verified','minute':'guest_60'}[k]]
            for who in ('resident','guest'):
                sig=row[who+'_trace']
                binding=(seed,who,row['admitted'] if who=='guest' else 0)
                assert sig and sig==trace.setdefault(binding,sig)
                def count(k):
                    return row[who+'_'+k]
                assert count('10')<=count('60')<=count('delivered')<=count('sent')<=count('planned')
                assert count('complete')*6<=count('verified')<=count('delivered')
            for tag in ('first','opening'):
                assert row[tag+'_proof180']<=row[tag+'_verified']<=row[tag+'_n']
            assert row['native_samples']==16640 and row['alarms']==384
            assert not any(row[k] for k in ('imports','remote_samples','cache_full','policy_denied'))
            assert not row['crossed'] or s.cap
            assert s.transit or not row['via']
            assert s.mode!='healthy' or not row['failed_tx']
            assert s.mode=='repair' or not (row['cloned'] or row['moved'])
            assert row['duplicates']<=row['cloned'] and row['cache_peak']<=4096
            assert row['peak_ms']<=1800000
            rows[key]=row
    assert set(rows)=={(name,n,seed) for name in sim.CASES for n in LAYOUTS for seed in SETS['all']}
    return rows


def percent(num,den):
    return round(100*num/den,4) if den else ''


def passed(row,tag):
    return 100*row[tag+'_verified']>99*row[tag+'_planned']


def operators(path,rows):
    """Reconcile operator counts with the regional totals from the same run."""
    data={}
    with Path(path).open(newline='') as stream:
        for r in csv.DictReader(stream):
            for k in ('radios','seed','prefix','admitted',*sim.BY_NETWORK):
                r[k]=int(r[k])
                assert r[k]>=0
            trial=(r['case'],r['radios'],r['seed'])
            key=(*trial,r['prefix'])
            assert key not in data and r['prefix'] in sim.PREFIX and r['case'] in sim.CASES
            assert r['resident_trace']==rows[trial]['resident_trace']
            assert r['admitted']==rows[trial]['admitted']
            data[key]=r
    for n in LAYOUTS:
        for name in sim.CASES:
            for seed in SETS['all']:
                trial=name,n,seed
                for field in sim.BY_NETWORK:
                    assert sum(data[(*trial,p)][field] for p in sim.PREFIX)==rows[trial][field],(trial,field)
            for prefix in sim.PREFIX:
                pairs=[(data[name,n,s,prefix],data[control(name),n,s,prefix]) for s in SETS['all']]
                out=dict(radios=n,case=name,prefix=prefix,role='home' if prefix==sim.PREFIX[sim.HOME] else 'host',
                         runs=len(pairs),admitted=rows[name,n,SETS['all'][0]]['admitted'])
                out.update({k:sum(r[k] for r,_ in pairs) for k in sim.BY_NETWORK})
                out['resident_passes']=sum(passed(r,'resident') for r,_ in pairs)
                for k,den in (('resident_verified','resident_planned'),('resident_10','resident_planned'),
                              ('resident_60','resident_planned'),('heard','listeners'),
                              ('native_landed','native_samples'),('alarms_done','alarms')):
                    assert all(r[den]==base[den] for r,base in pairs)
                    out[k+'_pct']=percent(out[k],out[den])
                    out[k+'_delta_pp']=percent(out[k]-sum(base[k] for _,base in pairs),out[den])
                out['license']=pairs[0][0]['license']
                yield out


def summary(rows):
    for label,seeds in SETS.items():
        for n in LAYOUTS:
            for name in sim.CASES:
                rs=[rows[name,n,seed] for seed in seeds]
                ref=[rows[control(name),n,seed] for seed in seeds]
                def total(k,group=rs):
                    return sum(r[k] for r in group)
                def ratio(k,den):
                    return percent(total(k),total(den))
                def delta(k,den):
                    assert all(a[den]==b[den] for a,b in zip(rs,ref))
                    return percent(total(k)-total(k,ref),total(den))
                first=rs[0]
                assert total('resident_planned')==len(seeds)*16887
                out=dict(population=label,radios=n,graph=first['graph'],case=name,control=control(name),
                         runs=len(rs),hours=total('hours'),requested=first['requested'],admitted=first['admitted'],
                         deferred_or_denied=first['requested']-first['admitted'])
                # Deferred people offer no air traffic. Also show the implied
                # coverage of equal demand if every applicant wanted service.
                out['applicant_dm_budget']=24*total('requested')
                out['all_applicants_verified_pct']=percent(total('guest_verified'),out['applicant_dm_budget'])
                for who in ('resident','guest'):
                    den=who+'_planned'
                    num=who+'_verified'
                    out[den]=total(den)
                    out[num]=total(num)
                    for field in ('10','60','delivered','verified'):
                        out[who+'_'+field+'_pct']=ratio(who+'_'+field,den)
                    out[who+'_dialog_pct']=percent(total(who+'_complete')*6,total(den))
                    out[who+'_passes']=sum(passed(r,who) for r in rs) if total(den) else ''
                    out[who+'_worst_pct']=min((percent(r[num],r[den]) for r in rs if r[den]),default='')
                out['joint_passes']=sum(passed(r,'resident') and passed(r,'guest') for r in rs) if first['admitted'] else ''
                out['resident_no_drop']=sum(a['resident_verified']>=b['resident_verified'] for a,b in zip(rs,ref))
                out['resident_lost_passes']=sum(passed(b,'resident') and not passed(a,'resident')
                                                 for a,b in zip(rs,ref))
                out['resident_worst_delta_pp']=min(percent(a['resident_verified']-b['resident_verified'],
                                                           a['resident_planned']) for a,b in zip(rs,ref))
                for k,den in (('resident_verified','resident_planned'),('resident_10','resident_planned'),
                              ('resident_60','resident_planned'),('heard','listeners'),
                              ('native_landed','native_samples'),('alarms_done','alarms')):
                    out[k+'_delta_pp']=delta(k,den)
                    if not k.startswith('resident'):
                        out[k+'_pct']=ratio(k,den)
                for tag in ('host0','host1','host2','exposed','window','opening','first'):
                    den=tag+'_n'
                    out[den]=total(den)
                    for field in ('verified','minute','proof180'):
                        k=tag+'_'+field
                        if k in first:
                            out[k+'_pct']=ratio(k,den)
                            if tag in ('opening','first'):
                                out[k]=total(k)
                for k in (*sim.STAGES,*sim.EXTRA,'crossed'):
                    out[k]=max(r[k] for r in rs) if k=='cache_peak' else total(k)
                for k in ('border','backhaul','tower'):
                    out[k+'_s_per_h']=round(total(k+'_ms')/(4*len(rs)*1000),3)
                out['max_site_tx_s']=max(r['peak_ms'] for r in rs)/1000
                out['license']=first['license']
                yield out


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument('trials',type=Path)
    cli.add_argument('--operators',type=Path,help='Validate and report the separate resident breakdown')
    args=cli.parse_args()
    if not __debug__:
        cli.error('Enable assertions')
    trials=read(args.trials)
    rows=list(operators(args.operators,trials) if args.operators else summary(trials))
    writer=csv.DictWriter(sys.stdout,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


if __name__=='__main__':
    main()
