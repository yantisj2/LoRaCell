#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation datasets CC BY 4.0.
"""Uneven, bursty offered demand at the same 24 physical sites. No network input."""
from argparse import ArgumentParser
from collections import Counter
import hashlib
import json
from multiprocessing import Pool
from pathlib import Path
import random
import sys
from unittest.mock import patch

import loracell_equal as eq
from loracell_equal import t,lc,pipe,GRAPHS,LEVELS
from loracell_receiver import Airspace,mesh,MODES,write
from loracell_reliability import a,Selective
from loracell_tiers import B,H,START,END

# Aggregated relay counts, https://cdme.sh/nodes.php, 2026-12-29 21:53:50 UTC.
# Descending r24, consecutive bins with boundaries round(j*380/24).
DAY=(76861,39900,16423,10162,7511,5318,4203,3522,2733,2378,1938,1622,1371,1172,
     937,725,668,511,429,306,214,164,92,19)
LAST=(4705,2057,1128,765,739,526,317,333,288,235,247,143,147,120,78,49,52,46,37,16,17,10,6,4)
PRIOR=tuple(x-y for x,y in zip(DAY,LAST))
RANK=(4,5,6,7,0,1,2,3,*range(8,24))
# Bellevue G2 published 65 TX in a busy 5 min vs 21,961 TX in 46.57 hours.
# Use the ratio for one rotating five-minute peak, not the raw TX as DM rate.
PEAK=65*12*46.57/21961
DEMAND=lc.load.demand
LOADS=('eighth','quarter','half','event','ten','plus','double')
NETWORKS=('single','town','faster','expanded',*MODES)


def demand(m,rates,pattern,participants):
    ctor=t.b.Post
    created=[]
    def record(*args,**kwargs):
        p=ctor(*args,**kwargs)
        created.append(p)
        return p
    # Keep the original offered conversations, reply intervals and local
    # flags. Only move who participates and when their conversation starts.
    with patch.object(t.b,'Post',record):
        DEMAND(m,rates,pattern,participants)
    rng=random.Random(m.a.seed+930041)
    assert len(created)%6==0
    for batch in m.traffic.values():
        batch[:]=[p for p in batch if p.topic not in lc.sb.PRIVATE]
    for j in range(0,len(created),6):
        group=created[j:j+6]
        old=group[0].born
        period=17*H if old<START else START if old<END else END
        if period==START:
            busy=rng.randrange(sum(PRIOR)+23*sum(LAST))<23*sum(LAST)
            period+=int(busy)*H
        else:
            busy=period==END
        weights=LAST if busy else PRIOR
        i=rng.choices(RANK,weights)[0]
        if group[0].topic=='local':
            u,v=rng.sample(participants[i],2)
        else:
            other=i
            while other==i:
                other=rng.choices(RANK,weights)[0]
            u,v=rng.choice(participants[i]),rng.choice(participants[other])
        # Distinct peak clock per catchment. Shift the phase on the hour.
        peak=(3*RANK.index(i)+5*(period//H))%12
        interval=rng.choices(range(12),[PEAK if k==peak else (12-PEAK)/11 for k in range(12)])[0]
        new=period+interval*(H//12)+rng.randrange(H//12)
        for p in group:
            p.born=17*H+(p.born+new-old-17*H)%(4*H)
            p.expires=p.born+H
            p.sender=u
            p.targets={m.home[v]:(v,)}
            m.traffic[p.born//B].append(p)
            u,v=v,u
        assert (START<=old<END)==(START<=group[0].born<END)


def simulate(plan,g,l,seed):
    peer=None
    if plan in MODES:
        peer=Airspace(mesh.Profile(plan,l,g),seed,'open')
        peer.run()
        m=peer.m
    else:
        run=pipe.Run('busy2' if plan=='single' else 'selective',l,plan,g)
        if plan=='town':
            with patch.object(a,'Regional',Selective):
                m=a.simulate(run,seed,beats=4*H//B)
        else:
            with patch.object(t,'Case',eq.Fleet):
                m=eq.simulate(run,seed,beats=4*H//B)
        assert len(m.issued)==m.stats['samples']==416*80
        assert max(m.air_by_board.values())<=2*H
    return m,peer


def replay(plan,g,l,seed):
    return observe(*simulate(plan,g,l,seed))


def observe(m,peer=None):
    c=pipe.score(m,peer)
    counters=Counter()
    trace=hashlib.sha256()
    for group in m.groups:
        opener=group[0]
        trace.update(str((opener.born,opener.sender,opener.targets,tuple(m.replies[p][1] for p in group[:-1]))).encode())
        if not START<=opener.born<END:
            continue
        close=opener.born+H
        for p in group:
            if peer:
                received=peer.ack.get(p,close)<close
            else:
                ack=m.receipts.get(p)
                received=bool(ack and m.done.get(ack.serial,close)<close)
            for key in ('busy' if opener.born>=START+H else 'calm',
                        'hot' if m.home[p.sender]==4 else 'rest'):
                counters[key]+=1
                counters[key+'_ok']+=received
    assert counters['busy']+counters['calm']==counters['hot']+counters['rest']==c['all_planned']
    assert counters['busy_ok']+counters['calm_ok']==counters['hot_ok']+counters['rest_ok']==c['all_verified']
    counts={k:c[k] for k in FIELDS}
    counts.update(counters)
    return dict(trace=trace.hexdigest(),counts=counts)


FIELDS=('all_planned submitted all_delivered all_verified lag_all_proof60 lag_local_n lag_remote_n '
        'lag_local_proof lag_remote_proof lag_local_ten lag_remote_ten dialogs return6 samples landed '
        'alarm_n alarm_done urgent_n urgent_verified regional_wanted regional60 regional_heard '
        'calm calm_ok busy busy_ok hot hot_ok rest rest_ok').split()


def job(args):
    plan,g,l,seed,folder=args
    if folder:
        f=folder/f'{plan}-{g}-{l}-{seed}.json'
        if f.exists():
            return json.loads(f.read_text())
    with patch.dict(t.LOADS,LEVELS),patch.object(lc.load,'demand',demand):
        row=replay(plan,g,l,seed)
    if folder:
        with f.open('x') as out:
            json.dump(row,out)
    return row


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--per-seed',type=Path)
    p.add_argument('--cache',type=Path,help='fresh folder or same revision only')
    p.add_argument('--levels',nargs='+',choices=LEVELS,default=LOADS)
    p.add_argument('--graphs',nargs='+',choices=GRAPHS,default=GRAPHS)
    p.add_argument('--plans',nargs='+',choices=NETWORKS,default=NETWORKS)
    args=p.parse_args()
    if not __debug__ or args.workers<1:
        p.error('use assertions and positive workers')
    if args.cache:
        args.cache.mkdir(exist_ok=True,parents=True)
    seeds=lc.SEEDS[:4]
    runs=[(n,g,l) for l in args.levels for g in args.graphs for n in args.plans]
    jobs=[(*r,s,args.cache) for r in runs for s in seeds]
    trials=[]
    totals=[]
    reference={}
    with Pool(args.workers,maxtasksperchild=6) as pool:
        results=pool.imap(job,jobs,chunksize=1)
        for plan,g,l in runs:
            group=[next(results) for _ in seeds]
            for seed,r in zip(seeds,group):
                values=(r['trace'],*[r['counts'][k] for k in ('calm','busy','hot','rest','samples',
                        'lag_local_n','lag_remote_n','regional_wanted','alarm_n','urgent_n')])
                assert reference.setdefault((l,seed),values)==values
            for s,items in [*zip(seeds,[[x] for x in group]),(None,group)]:
                counts={k:sum(x['counts'][k] for x in items) for k in FIELDS}
                row=dict(plan=plan,graph=g,load=l,seeds=str(s) if s else ' '.join(map(str,seeds)),
                         hours=2*len(items),clients=416,radios={'expanded':48,'town':36,'faster':36}.get(plan,24),
                         **counts,license='CC BY 4.0, Jonathan Yantis')
                (trials if s else totals).append(row)
    write(sys.stdout,totals)
    if args.per_seed:
        with args.per_seed.open('w',newline='') as f:
            write(f,trials)


if __name__=='__main__':
    main()
