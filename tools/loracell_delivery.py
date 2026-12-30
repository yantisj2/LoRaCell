#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Count first arrival per listener, complete posts and receipt deadlines."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch
import json
import sys

import loracell_targeted as study
from loracell_targeted import d,shared,lc,t,LEVELS,GRAPHS
from loracell_dynamic import START,END,H,pipe

S=H//3600
LIMITS=(10,60,180,600,3600)
SPLITS=('dm','proof','listeners','reach95','reach99','everyone')
EXTRA=['posts','conversations','completed']+[k+str(s) for k in SPLITS for s in LIMITS]


def score(m,peer,heard):
    row=d.observe(m,peer)
    c=row['counts']
    x=Counter()
    for p in m.group_offer:
        if p.topic!='regional' or not START<=p.born<END:
            continue
        n=sum(map(len,p.targets.values()))-1
        assert n==103 and len(heard[p])==len(p.heard)<=n
        x['posts']+=1
        for s in LIMITS:
            received=sum(0<dt<=s*S for dt in heard[p])
            x[f'listeners{s}']+=received
            x[f'reach95{s}']+=100*received>=95*n
            x[f'reach99{s}']+=100*received>=99*n
            x[f'everyone{s}']+=received==n
    for group in m.groups:
        if not START<=group[0].born<END:
            continue
        close=group[0].born+H
        x['conversations']+=1
        complete=True
        for p in group:
            if peer is None:
                start=p.born
                end=m.done.get(p.serial,close) if p in m.generated else close
                receipt=m.receipts.get(p)
                ack=m.done.get(receipt.serial,close) if receipt else close
            else:
                start=peer.birth.get(p,close)
                end=peer.done.get(p,close)
                ack=peer.ack.get(p,close)
            complete &= end<close
            for s in LIMITS:
                x[f'dm{s}']+=end<close and end-start<=s*S
                x[f'proof{s}']+=ack<close and ack-start<=s*S
        x['completed']+=complete
    assert x['listeners60']==c['regional60'] and x['posts']*103==c['regional_wanted']
    assert x['dm3600']==c['all_delivered'] and x['proof3600']==c['all_verified']
    assert x['dm10']==c['lag_local_ten']+c['lag_remote_ten']
    assert x['completed']>=c['return6'] and x['conversations']*6==c['all_planned']
    assert x['proof60']==c['lag_all_proof60'] and x['conversations']==c['dialogs']
    assert x['listeners3600']<=c['regional_heard']
    c.update({k:x[k] for k in EXTRA})
    return row


def job(args):
    plan,g,l,seed,folder=args
    if folder:
        f=folder/f'{plan}-{g}-{l}-{seed}.json'
        if f.exists():
            return json.loads(f.read_text())
    heard=defaultdict(list)
    receive=pipe.Trial.receive_down
    flood=d.Airspace.receive_group
    def tower(self,delivery,pri,now,*args):
        p=delivery.post
        before=len(p.heard)
        res=receive(self,delivery,pri,now,*args)
        if p.topic=='regional' and START<=p.born<END:
            heard[p].extend([now-p.born]*(len(p.heard)-before))
        return res
    def mesh(self,p,*args):
        before=len(p.heard)
        res=flood(self,p,*args)
        if p.topic=='regional' and START<=p.born<END:
            heard[p].extend([self.now-p.born]*(len(p.heard)-before))
        return res
    with patch.dict(t.LOADS,LEVELS),patch.object(lc.load,'demand',d.demand), \
         patch.object(pipe.Trial,'receive_down',tower),patch.object(d.Airspace,'receive_group',mesh):
        if plan in d.NETWORKS:
            m,peer=d.simulate(plan,g,l,seed)
        else:
            model=shared.run_model if plan in shared.PLANS else study.run_model
            m,peer=model(plan,g,l,seed),None
        if peer is None:
            assert len(m.issued)==m.stats['samples']==416*80 and len(m.landed)==m.stats['sensor_core']
            assert getattr(m,"board_peak",m.peak)<=H//2 and max(m.air_by_board.values())<=2*H
        row=score(m,peer,heard)
        row['radios']=24 if peer else m.test.boards
        row['tx_us']=sum(peer.stations.values()) if peer else sum(m.air_by_board.values())
    if folder:
        with f.open('x') as out:
            json.dump(row,out)
    return row


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--per-seed',type=Path)
    p.add_argument('--cache',type=Path)
    p.add_argument('--levels',nargs='+',choices=LEVELS,default=['eighth','plus'])
    p.add_argument('--graphs',nargs='+',choices=GRAPHS,default=GRAPHS)
    p.add_argument('--plans',nargs='+',choices=set(d.NETWORKS)|shared.PLANS.keys()|study.PLANS.keys(),
                   default=['single','spread','pair4','expanded',*d.MODES])
    p.add_argument('--seeds',nargs='+',type=int,default=lc.SEEDS[:4])
    args=p.parse_args()
    seeds=args.seeds
    if not __debug__ or args.workers<1 or len(set(seeds))!=len(seeds):
        p.error('use assertions, positive workers and unique seeds')
    if args.cache:
        args.cache.mkdir(exist_ok=True,parents=True)
    runs=[(n,g,l) for l in args.levels for n in args.plans for g in args.graphs]
    jobs=[(*r,s,args.cache) for r in runs for s in seeds]
    trials=[]
    totals=[]
    reference={}
    with Pool(args.workers,maxtasksperchild=6) as pool:
        results=pool.imap(job,jobs,chunksize=1)
        for plan,g,l in runs:
            group=[next(results) for _ in seeds]
            for seed,r in zip(seeds,group):
                signature=(r['trace'],*[r['counts'][k] for k in ('calm','busy','hot','rest','samples',
                           'lag_local_n','lag_remote_n','regional_wanted','alarm_n','urgent_n')])
                assert reference.setdefault((l,seed),signature)==signature
            for s,items in [*zip(seeds,[[x] for x in group]),(None,group)]:
                counts={k:sum(x['counts'][k] for x in items) for k in d.FIELDS+EXTRA}
                row=dict(plan=plan,graph=g,load=l,seeds=str(s) if s is not None else ' '.join(map(str,seeds)),
                         hours=2*len(items),clients=416,radios=items[0]['radios'],**counts,
                         tower_tx_s_h=round(sum(x['tx_us'] for x in items)/(4e6*len(items)),3),
                         passed=sum(100*x['counts']['all_verified']>=99*x['counts']['all_planned'] for x in items),
                         trace=items[0]['trace'] if s is not None else '',license='CC BY 4.0, Jonathan Yantis')
                (trials if s is not None else totals).append(row)
    d.write(sys.stdout,totals)
    if args.per_seed:
        with args.per_seed.open('w',newline='') as f:
            d.write(f,trials)


if __name__=='__main__':
    main()
