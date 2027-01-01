#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Group scheduled HTV4 receives across distinct authenticated field watches."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import median

import diagnostics as d
from carrier import layout, TRAIN, uplink
from timing_check import ticks
from loracell_config import require


def delta(n,h,order,pattern='base'):
    """RxDone minus modeled end, using the same second's tower TX target.

    A CRC error can still yield an RxDone edge. Never substitute host/polling
    time for a missing edge. Subtract the typical modem delay later by class.
    """
    v=h['L',n]
    i=uplink(n,pattern)
    if v[7-i] not in (2,66) or not v[9-i]:
        return None
    b=n//30
    c=h['C',b]
    rate=c[4]
    require(abs(rate-80000000)<=40000,'Invalid tower clock')
    t,_,_,_,_,data,ack=layout(n,order,pattern)
    end=t+data+(0 if i else 30000+ack)
    # Some five-second windows have three uplinks within a second.
    # Use a known tower launch, never a conditional ACK that may be absent.
    start=n//3*3
    k=next((j for j in range(start,start+3) if not uplink(j,pattern)),start-1)
    ref=h['L',k][10] if k%30 else c[10]
    return ticks(v[9-i],ref)*1e6/rate-(end-layout(k,order)[0])


def counts(rows, key):
    grouped=defaultdict(list)
    for r in rows:
        grouped[r[key]].append(r)
    return {k:dict(planned=len(g),missed=sum(not r['ok'] for r in g),
                   witnessed=sum(r['sent'] is True for r in g),
                   witnessed_missed=sum(not r['ok'] and r['sent'] is True for r in g))
            for k,g in sorted(grouped.items())}


def analyze(docs,target):
    """Preserve scheduled opportunities separately from client-confirmed sends."""
    require(docs,'No captures')
    rows=[]
    watches=[]
    seen=set()
    for doc in docs:
        p,h,reports=d.events(doc,target)
        require('field_bytes' in p and p['id'] not in seen and doc['origin']==docs[0]['origin']
                and p.get('client_dbm',-9)==docs[0]['events'][0][1].get('client_dbm',-9),
                'Need distinct field sessions with the same origin and client drive')
        seen.add(p['id'])
        result=d.replay(doc,target)
        require(result['tower']['carrier_logs']==p['beats']+TRAIN and
                sum(tag=='L' for tag,n in h)==29*p['beats'],'Incomplete tower log')
        pattern=p.get('pattern','base')
        signal={int(n):(int(rssi)/2,int(snr)/4) for _,_,n,rssi,snr in
                (s.split() for s in doc.get('radio',[]))}
        checks=[w['timing'] for w in result['rows'] if w['status']=='observed']
        watches.append(dict(pattern=pattern,session=p['id'],start=p['start'],received=len(reports),
            expected=result['expected'],confirmed=result['reported_turns'],
            timing=dict(Counter(t['status'] for t in checks)),
            timing_reasons=dict(Counter(t['reason'] for t in checks if 'reason' in t)),
            peak_us=max((t['peak_us'] for t in checks if 'peak_us' in t),default=None),
            paired_windows=sum('peak_us' in t for t in checks),
            covered_uplink=sum(h['L',b*30+j][4] for b in reports for j in range(1,30) if uplink(j,pattern)),
            covered_downlink_receipts=sum(h['L',b*30+j][5] for b in reports for j in range(1,30) if not uplink(j,pattern)),
            brackets=[bad for (tag,n),v in h.items() if tag=='L' and (bad:=d.tower_trigger(n,v,pattern))],
            carriers=dict(Counter(r['carrier'] for r in reports.values())),
            client_downlinks=sum(r['downlink']['valid'] for r in reports.values()),
            client_returns=sum(r['uplink']['receipts'] for r in reports.values())))
        for (tag,n),v in h.items():
            if tag!='L':
                continue
            b,pos=divmod(n,30)
            i=uplink(n,pattern)
            w=reports.get(b)
            sent=None
            if w:
                if i:
                    sent=w['uplink']['sent']==15
                elif w['receipt_sent_map'] is not None:
                    sent=bool(w['receipt_sent_map'] & (1<<pos))
            require(not v[5] or sent is not False,'Client and tower disagree on transmission')
            irq=v[7-i]
            cause={0:'no_irq',32:'header',66:'crc',512:'timeout',2:'invalid'}.get(irq,hex(irq))
            mapping=pattern if pattern in d.carrier.FIVE else 'swap' if d.carrier.swapped(b,pattern) else 'base'
            phase=layout(n,p['order'],pattern)[0]%1000000//1000
            if sent is False:
                cause='not_sent'
            rows.append(dict(session=p['id'],turn=n,beat=b,position=pos,phase_ms=phase,
                             mapping=mapping,mapped_pos=f'{mapping} {pos}',
                             rssi=signal[n][0] if n in signal else None,
                             snr=signal[n][1] if n in signal else None,
                             sf_phase=f'SF{v[0]} +{phase}ms',
                             kind='data' if i else 'receipt',sf=v[0],size=v[1] if i else 16,
                             center=v[3-i],ok=bool(v[5]),sent=sent,irq=irq,
                             outcome='ok' if v[5] else cause,lag=delta(n,h,p['order'],pattern)))
    out={}
    for kind in ('data','receipt'):
        group=[r for r in rows if r['kind']==kind]
        baseline=defaultdict(list)
        for r in group:
            if r['ok'] and r['lag'] is not None:
                baseline[r['sf'],r['size']].append(r['lag'])
        for r in group:
            reference=baseline[r['sf'],r['size']]
            lag=r.pop('lag')
            r['relative_done_us']=(round(lag-median(reference),3)
                                   if lag is not None and len(reference)>=5 else None)
        out[kind]={k:counts(group,k) for k in ('session','sf','center','phase_ms','sf_phase','position','beat','mapping','mapped_pos')}
        samples=[r for r in group if r['rssi'] is not None]
        out[kind]['successful_signal']=dict(n=len(samples),
            median_dbm=median(r['rssi'] for r in samples) if samples else None,
            median_snr_db=median(r['snr'] for r in samples) if samples else None)
        out[kind].update(outcomes=dict(Counter(r['outcome'] for r in group)),
                         total=len(group),received=sum(r['ok'] for r in group),
                         unobserved_client=sum(r['sent'] is None for r in group),
                         missed=[r for r in group if not r['ok']])
        for valid in (True,False):
            values=[abs(r['relative_done_us']) for r in group
                    if r['ok']==valid and r['relative_done_us'] is not None]
            out[kind]['valid_time' if valid else 'miss_time']=dict(
                measured=len(values),median_abs_us=median(values) if values else None,
                peak_abs_us=max(values,default=None))
    return dict(origin=docs[0]['origin'],client_dbm=docs[0]['events'][0][1].get('client_dbm',-9),
                watches=watches,**out)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('runs',nargs='+',type=Path)
    cli.add_argument('--twin',required=True,type=Path)
    cli.add_argument('--node',required=True)
    cli.add_argument('--manifest',type=Path)
    cli.add_argument('--generation',type=int,default=1)
    cli.add_argument('--plan-version',type=int,default=1)
    args=cli.parse_args()
    target=d.binding(args.twin,args.node,args.generation,args.plan_version)
    d.desired_image(args.twin,target,args.manifest,args.plan_version)
    result=analyze([json.loads((p/'tower.json').read_bytes()) for p in args.runs],target)
    print(json.dumps(result,indent=2))
