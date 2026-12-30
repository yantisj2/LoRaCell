#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Recompute pooled rates, worst trials and paired whole-trace intervals."""
import argparse
import csv
import io
from collections import Counter, defaultdict
from pathlib import Path
from random import Random

METRICS = {
    'pending':('pending_ok','pending_n'),
    'pending180':('pending_180','pending_n'),
    'accepted':('accepted_ok','accepted_n'),
    'exposed':('exposed_ok','exposed_n'),
    'data_needed':('waiting_data_ok','waiting_data_n'),
    'proof_needed':('waiting_proof_ok','waiting_proof_n'),
    'opened':('opened_proof','opened_n'),
    'weak':('cut_weak_verified','cut_weak_planned'),
    'submitted':('sent_proof','sent_n'),
    'live':('sent_live','sent_n'),
    'routine':('cut_landed','cut_samples'),
    'critical':('cut_alarm_ok','cut_alarms'),
    'regional60':('cut_region60','cut_listeners'),
    'regional':('cut_heard','cut_listeners'),
    'event60':('cut_event_ok','event_people'),
    'group_ul60':('group_ul60','cut_listeners'),
    'group_air60':('group_air60','cut_listeners'),
    'first90':('first_ok','first_n'),
    'straddling':('cross_final','cross_n'),
    'prior_sensor':('pre_landed','pre_samples'),
    'residents':('boot_done','boot_n'),
    'applicants':('new_done','new_n'),
    'all':('all_proof','all_n'),
    'all_routine':('landed','samples'),
    'all_critical':('alarms_done','alarms'),
    'all_regional60':('region60','listeners'),
    'all_event60':('event_ok','event_n'),
}

def ratio(r,num,den):
    return 100*r[num]/r[den]

def pooled(group):
    total=Counter()
    for r in group:
        total.update({k:int(v) for k,v in r.items() if v.isdigit()})
    return total

def read(root):
    with (root/'runs.csv').open() as f:
        rows=list(csv.DictReader(f))
    check={}
    panels=defaultdict(dict)
    for row in rows:
        # All-local event traffic has exactly 22 members including its
        # publisher. The inherited cut_event_n includes that publisher.
        assert int(row['cut_event_n'])%22==0
        row['event_people']=str(int(row['cut_event_n'])//22*21)
        assert int(row['cut_event_ok'])<=int(row['event_people'])
        site,policy,seed=row['panel'],row['policy'],int(row['seed'])
        required='full_trace resident_trace all_n opened_n cut_weak_planned cut_samples cut_alarms cut_listeners cut_event_n boot_n new_n'
        if 'steady' not in policy:
            required+=' pending_n exposed_n accepted_n waiting_data_n waiting_proof_n drop_access drop_links drop_custody'
        for k in required.split():
            assert row[k]==check.setdefault((site,seed,k),row[k]),(site,policy,seed,k)
        for cohort in ('pooled','additional' if seed>=61441 else 'initial'):
            group=panels[site,cohort,policy]
            assert seed not in group
            group[seed]=row
    return panels

def summarize(panels):
    for (site,cohort,policy),group in sorted(panels.items()):
        if cohort!='pooled' and len(group)==len(panels[site,'pooled',policy]):continue
        total=pooled(group.values())
        out=dict(panel=site,cohort=cohort,policy=policy,runs=len(group))
        for metric,(num,den) in METRICS.items():
            out[metric+'_ok']=total[num]
            out[metric+'_n']=total[den]
            out[metric+'_pct']=round(ratio(total,num,den),4) if total[den] else ''
        for k in ('opened','submitted','pending','regional60','routine'):
            x,y=METRICS[k]
            scores=[100*int(r[x])/int(r[y]) for r in group.values() if int(r[y])]
            out[k+'_worst']=round(min(scores),4)
            out[k+'_under99']=sum(v<99 for v in scores)
        for k in ('tower_us','backhaul_us','client_us','early_us','drop_access','drop_links',
                  'drop_custody','forwarded_probe','returned_proof','echo_ul','restored'):
            out[k+'_mean']=round(total[k]/len(group),2)
        out['peak_queue']=max(int(r['peak_queue']) for r in group.values())
        out['peak_site_us']=max(int(r['site_peak_us']) for r in group.values())
        yield out

def contrasts(panels):
    for (site,cohort,policy),group in sorted(panels.items()):
        if cohort!='pooled' or policy in ('cold','warm') or 'steady' in policy:continue
        for ref in ('cold','warm','probe','probe_slot'):
            if ref==policy or (site,cohort,ref) not in panels:continue
            base=panels[site,cohort,ref]
            seeds=sorted(group.keys() & base.keys())
            if len(seeds)<8:continue
            rng=Random(69121)
            draws=[rng.choices(range(len(seeds)),k=len(seeds)) for _ in range(2000)]
            for metric in ('pending','pending180','accepted','exposed','opened','weak','submitted',
                           'routine','critical','regional60','regional','event60','all','prior_sensor'):
                num,den=METRICS[metric]
                pairs=[(int(group[k][num]),int(group[k][den]),int(base[k][num]),int(base[k][den])) for k in seeds]
                def delta(index):
                    a,b,c,d=map(sum,zip(*(pairs[i] for i in index)))
                    return 100*(a/b-c/d)
                values=sorted(delta(x) for x in draws)
                yield dict(panel=site,policy=policy,reference=ref,runs=len(seeds),metric=metric,
                           points=round(delta(range(len(seeds))),4),
                           low=round(values[49],4),high=round(values[1949],4))

def render(records):
    buf=io.StringIO()
    rows=list(records)
    w=csv.DictWriter(buf,list(rows[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=Path(__file__).resolve().parents[2]/'docs/loracell-cold')
    parser.add_argument('--write',action='store_true')
    args=parser.parse_args()
    assert __debug__
    tables=read(args.data)
    for name,fn in [('summary',summarize),('paired',contrasts)]:
        file=args.data/(name+'.csv')
        result=render(fn(tables))
        if args.write:file.write_text(result)
        else:assert file.read_text()==result,name
    print('Checked',sum(len(v) for k,v in tables.items() if k[1]=='pooled'),'trials')
