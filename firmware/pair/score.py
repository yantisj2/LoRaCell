# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Reconcile the two independent RF event logs. Unknown outcomes stay in the denominator."""
import argparse
import json
import math
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
from qk_cell import rf


def distribution(samples):
    if not samples:
        return None
    s=sorted(samples)
    return dict(n=len(s),min=s[0],median=s[(len(s)-1)//2],p95=s[math.ceil(.95*len(s))-1],max=s[-1])


def layout(plan,n):
    version=plan.get('version',1)
    assert version in (1,3,4) and (version!=4 or plan['direction']=='D')
    sf,size,cr=5+(n%32+n//32)%6,40,6
    if version==4 and n%20==0:
        sf,size=(7 if n//20%9 else 8),76
        if n//20%18==0:
            size,cr=108,7
    air=rf(sf,size,cr)
    return sf,air,(air+30000 if version!=1 else 260000)


def score(path):
    if not __debug__:
        raise RuntimeError("Assertions required")
    lines=[json.loads(line) for line in path.read_text().splitlines()]
    (plan,)=[v for _,r,v in lines if r=='plan']
    order=plan['order']
    assert sorted(order)==list(range(32))
    assert plan['start']%10==0 and plan['direction'] in ('U','D')
    origin,dest=('T','H') if plan['direction']=='U' else ('H','T')
    token=plan['id']
    count=plan['count']
    assert 0<count<=384
    rows={}
    ends={}
    armed=set()
    for _,role,line in lines:
        if role=='plan':
            continue
        assert role in (origin,dest)
        if line=='ARMED':
            assert role not in armed
            armed.add(role)
        if line.startswith('END '):
            assert role not in ends
            ends[role]=line
        if not line.startswith('E '):
            continue
        fields=line.split()
        assert role in armed and role not in ends and fields[1]==token and len(fields)==22
        row=list(map(int,fields[2:]))
        n,utc,sf,a,b=row[:5]
        assert 0<=n<count and (role,n) not in rows
        assert utc==(plan['start']+n//2)%86400 and sf==layout(plan,n)[0]
        assert a==order[n%32] and b==order[(n+16)%32]
        assert all(row[j] in (0,1) for j in (5,6,19))
        rows[role,n]=row

    totals={sf:dict(planned=0,data_tx=0,delivered=0,ack_tx=0,confirmed=0) for sf in range(5,11)}
    timing={role:{k:[] for k in ('tx_before_cs_us','tx_after_cs_us','tx_done_minus_model_us',
                                  'rx_done_minus_model_us','rssi_dbm','snr_db')} for role in (origin,dest)}
    pairs=set()
    exceptions=[]
    missed=[]
    guards=[]
    outstanding={}
    last_launch={}
    for n in range(count):
        sf,data_air,delay=layout(plan,n)
        item=totals[sf]
        item['planned']+=1
        tx,rx=rows.get((origin,n)),rows.get((dest,n))
        if tx is None or rx is None:
            missed.append(n)
            continue
        dtx=tx[5] and tx[7]==1
        data=dtx and rx[5] and rx[7]==2
        atx=data and rx[6] and rx[11]==1
        ack=atx and tx[6] and tx[11]==2
        for label,val in zip(('data_tx','delivered','ack_tx','confirmed'),(dtx,data,atx,ack)):
            item[label]+=int(val)
        if ack:
            pairs.add((sf,tx[3],tx[4]))
        else:
            missed.append(n)
        for role,row,sending,pos in [(origin,tx,dtx,7),(dest,rx,atx,11)]:
            if not sending:
                continue
            air=(data_air if pos==7 else rf(sf,16))
            start=n*500000+(0 if pos==7 else delay)
            ch=row[3 if pos==7 else 4]
            if (role,ch) in last_launch:
                assert start-last_launch[role,ch]>=10000000+200000
            last_launch[role,ch]=start
            clock=timing[role]
            lo,hi,done=row[pos+1:pos+4]
            assert lo<=hi<done and row[18]==3
            # Only bracket command release relative to each device's PPS ISR.
            # A boundary that crosses the tolerance is ambiguous.
            if lo < -5 or hi > 5:
                exceptions.append(dict(role=role,seq=n,sf=sf,channel=ch,
                                       frame='data' if pos==7 else 'receipt',
                                       before_us=lo,after_us=hi,
                                       outside=lo>5 or hi < -5))
            clock['tx_before_cs_us'].append(lo)
            clock['tx_after_cs_us'].append(hi)
            clock['tx_done_minus_model_us'].append(done-air)
            if outstanding:
                guards.append(start+lo-outstanding['last'])
            outstanding['last']=start+done
        for role,row,received,pos in [(origin,tx,ack,11),(dest,rx,data,7)]:
            if received:
                assert row[pos+1]<=row[pos+2]<0
                clock=timing[role]
                clock['rx_done_minus_model_us'].append(row[pos+3]-(data_air if pos==7 else rf(sf,16)))
                clock['rssi_dbm'].append(row[15]/2)
                clock['snr_db'].append(row[16]/4)
    result=dict(direction=plan['direction'],planned=count,board_reports=len(rows),
                ended=len(ends)==2 and all(s==f'END {token} {count} OK' for s in ends.values()),
                confirmed_grid=len(pairs),missing_or_failed=missed,by_sf=totals,
                guard_us=distribution(guards),cs_5us_exceptions=exceptions,
                timing={r:{k:distribution(v) for k,v in a.items()} for r,a in timing.items()})
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture',type=Path)
    args=parser.parse_args()
    report=score(args.capture)
    print(json.dumps(report,indent=2))
    if not report['ended'] or report['missing_or_failed']:
        sys.exit(1)
