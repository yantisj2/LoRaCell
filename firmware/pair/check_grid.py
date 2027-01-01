# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Audit the two single-board control sweeps. These cannot score peer delivery."""
import argparse
from collections import Counter
import json
from pathlib import Path
from score import distribution,rf


def grid(path,tx):
    if not __debug__:
        raise RuntimeError('Assertions required')
    lines=path.read_text().splitlines()
    plan,=[x.split() for x in lines if len(x.split())==2 and len(x.split()[0])==64]
    order=bytes.fromhex(plan[0])
    start=int(plan[1])
    assert sorted(order)==list(range(32)) and start%10==0
    entries=[line.split()[1:] for line in lines if len(line.split())>1]
    assert entries.count(['ARMED'])==1
    assert all(v[0] not in ('REFUSED','STOP') for v in entries)
    messages=[v for v in entries if v[0]=='E']
    assert len(messages)==192
    token=messages[0][1]
    assert entries[-1]==['END',token,'192','OK']
    samples={s:[] for s in range(5,11)}
    per_channel=Counter()
    last={}
    low=[]
    high=[]
    reuse=[]
    total=0
    for i,v in enumerate(messages):
        assert len(v)==22 and v[1]==token
        r=list(map(int,v[2:]))
        sf=r[2]
        assert r[:5]==[i,(start+i//2)%86400,5+(i%32+i//32)%6,order[i%32],order[(i+16)%32]]
        assert r[5:8]==[int(tx),0,int(tx)] and r[11]==0 and r[18:]==[3,1]
        assert r[8]<=r[9]<r[10]
        if tx:
            assert r[12]<=r[13]<0 and r[14]>=rf(sf,16)+20000
        else:
            assert r[12:15]==[0,0,0] and r[10]>=rf(sf,40)+20000
        low.append(r[8]+(0 if tx else 15000))
        high.append(r[9]+(0 if tx else 15000))
        samples[sf].append(r[10]-rf(sf,40)-(0 if tx else 20000))
        total+=rf(sf,40)
        per_channel[sf,r[3]]+=1
        if r[3] in last:
            reuse.append(500000*(i-last[r[3]]))
        last[r[3]]=i
    assert len(per_channel)==192 and max(per_channel.values())==1
    assert min(reuse)>=10200000
    return dict(role='tx' if tx else 'rx_empty',planned=192,utc_epoch=start,
                tx_done=192 if tx else 0,receipts=0,centers=len(last),grid=len(per_channel),
                min_reuse_us=min(reuse),modeled_airtime_us=total if tx else 0,
                before_cs_us=distribution(low),after_cs_us=distribution(high),
                after_cs_over_5us=sum(x>5 for x in high),
                after_cs_at_most_1us=sum(x<=1 for x in high),
                event_minus_expected_us=distribution(sum(samples.values(),[])),
                by_sf_us={s:distribution(v) for s,v in samples.items()})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['rx_empty','tx'])
    p.add_argument('trace',type=Path)
    args=p.parse_args()
    print(json.dumps(grid(args.trace,args.mode=='tx'),indent=2))
