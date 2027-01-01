# Copyright (c) 2026 Jonathan Yantis. MIT. Derived data CC BY 4.0.
"""Audit matched workload, outcomes and pressure for each tested exchange time."""
import csv
from pathlib import Path
import sys
from .replay import CASES,SEEDS,ARMS
from .memory import write,LICENSE

META={'pools','max_links','peak_bytes','end_queued','exchange_us'}
def summarize(path):
    rows=[]
    for file in ('mixed','outage'):
        with (path/(file+'.csv')).open() as f:
            rows.extend(csv.DictReader(f))
    index={(r['case'],int(r['seed']),r['pools'],int(r['exchange_us'])):r for r in rows}
    seeds=SEEDS[:len(set(r['seed'] for r in rows))]
    assert len(index)==len(rows) and seeds
    assert set(index)=={(c,s,p,d) for c in CASES for s in seeds for p,d in ARMS}
    for case in CASES:
        cut=case.startswith('home')
        match=('resident_trace resident_planned cut_planned cut_weak_planned alarms samples listeners' if cut
               else 'trace group_trace all_planned samples alarm_n regional_wanted cohort offered c_appointments')
        keys=('resident_planned resident_verified cut_weak_planned cut_weak_verified alarms alarms_done samples landed listeners heard bus_missed bus_deadline receipt_drop post_drop sample_drop group_drop' if cut
              else 'all_planned all_verified lag_all_proof60 samples landed alarm_n alarm180 regional_wanted hear10 hear60 offered received c_appointments c_duplicates queue_drop wifi_missed')
        pairs=([('resident_verified','resident_planned'),('cut_weak_verified','cut_weak_planned'),
                ('alarms_done','alarms'),('landed','samples'),('heard','listeners')] if cut else
               [('all_verified','all_planned'),('hear10','regional_wanted'),('hear60','regional_wanted'),
                ('alarm180','alarm_n'),('landed','samples'),('received','offered')])
        for policy,us in ARMS:
            tests=[index[case,s,policy,us] for s in seeds]
            same=0
            for s,r in zip(seeds,tests):
                control=index[case,s,'fixed',3000]
                assert all(r[k]==control[k] for k in match.split())
                if policy=='roles': assert 1<=int(r['max_links'])<=8
                if not cut:
                    assert int(r['cap'])==2048 and int(r['c_largest'])<=2048
                    assert int(r['no_seat'])==0 and int(r['wifi_overflow'])==0
                same+=all(r[k]==control[k] for k in r if k not in META)
            if us==3000: assert same==len(seeds)
            out=dict(case=case,pools=policy,exchange_us=us,runs=len(seeds),identical=same)
            for k in keys.split(): out[k]=sum(int(r[k]) for r in tests)
            for k,d in pairs:
                assert 0<=out[k]<=out[d]
                out[k+'_pct']=round(100*out[k]/out[d],4)
            k,d=pairs[0]
            out['runs99']=sum(100*int(r[k])>=99*int(r[d]) for r in tests)
            out['peak']=max(int(r['peak_queue' if cut else 'queue_peak']) for r in tests)
            yield dict(**out,license=LICENSE)

if __name__=='__main__':
    if not __debug__: raise SystemExit('Enable assertions')
    folder=Path(sys.argv[1])
    result=list(summarize(folder))
    for name in ('mixed','outage'):
        write(folder/(name+'-summary.csv'),(r for r in result if r['case'].startswith('home')==(name=='outage')))
