#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Six-hub offline region. Two triangular backbones joined by mountain passes."""
import argparse
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
import json
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_active as active
from loracell_active import pipe, t, lc, B, H, S, START, END
from loracell_pipeline import mesh

HUBS=tuple(range(6))
LEAVES=tuple(range(6,36))
# Both sides have 15 leaves. Move quiet sites within a valley, never between
# valleys, preserving every DM pair, busy site, RF tier and cross-pass demand.
SHAPES={'even':(5,5,5,5,5,5), 'uneven':(9,4,2,8,4,3), 'pinched':(12,2,1,11,3,1)}
ROUNDS=(((0,3),(1,2),(4,5)),((0,1),(3,4)),((0,2),(3,5)))
PASSES={'pass':ROUNDS,'bypass':(*ROUNDS[:2],ROUNDS[2]+((1,4),))}
TOWNS=(1200,960,420,1140,720,360)
HEAVY=(0,1,3,4)
CLIENTS=6*48+6*24+24*8
LISTENERS=CLIENTS//4-1
TARGET=6*144+sum(TOWNS)+24*12
ORIGINAL_ERASURE=t.erasure


def parents(shape):
    widths=SHAPES[shape]
    result={i:i%6 for i in range(12)}
    for side in (0,3):
        owners=[h for h in range(side,side+3) for _ in range(widths[h]-1)]
        # Stripe the placement-loss classes on each side.
        leaves=[i for i in range(12,36) if i%6 in range(side,side+3)]
        assert len(owners)==len(leaves)
        result.update(zip(leaves,owners))
    return dict(sorted(result.items()))


@dataclass(frozen=True)
class Region(t.Case):
    def __post_init__(self):
        assert self.graph in t.ROUNDS and self.plan in (*PLANS,'split')
        assert self.load=='festival' and not self.cut and self.rf=='poor'

    @property
    def upgraded(self):
        return tuple(h+6 for h in HEAVY) if self.plan=='ridge' else ()

    @property
    def dual(self):
        return self.upgraded

    def radios_at(self,i):
        if self.plan=='shared':
            return 1
        if i in HUBS:
            return 2+int(self.plan in ('ridge','boost') and i in HEAVY)
        return 1+int(i in self.upgraded)

    @property
    def boards(self):
        return sum(map(self.radios_at,t.PARENT))

    def demand(self,i):
        if i in HUBS:
            return 144,.35
        if i<12:
            return TOWNS[i-6],.50
        return 12,.25

    def feeders(self,tick,pair):
        for h in HUBS:
            edges=[e for e,i in enumerate(LEAVES) if t.PARENT[i]==h]
            lanes=min(max(1,self.radios_at(h)-1),len(edges))
            for lane in range(lanes):
                yield edges[((2*tick+pair)*lanes+lane)%len(edges)],lane

    def dedicated(self,tick,pair):
        return [LEAVES.index(i) for i in self.upgraded]


def loss(a,x,y,sf,tick):
    if (x,y) in ((0,3),(1,4)):
        return 9
    return ORIGINAL_ERASURE(a,x,y,sf,tick)


@contextmanager
def fixture(shape,link):
    """Use the tier engine and its timetable checks in one isolated worker."""
    graph=shape+link
    parent=parents(shape)
    with patch.multiple(t,HUBS=HUBS,PARENT=parent,ORDER=LEAVES,Case=Region,erasure=loss), \
         patch.dict(t.ROUNDS,{graph:PASSES[link]}),patch.object(mesh,'CLIENT',36), \
         patch.object(active,'population',lambda role:t.population(None)), \
         patch.object(lc,'fixed',lambda case,i:False):
        yield graph


def measure(m,peer=None):
    c=pipe.score(m,peer)
    for group in m.groups:
        if not START<=group[0].born<END:
            continue
        close=group[0].born+H
        for p in group:
            src=m.home[p.sender]
            dst=next(iter(p.targets))
            if t.PARENT[src]//3==t.PARENT[dst]//3:
                continue
            if peer is None:
                receipt=m.receipts.get(p)
                ack=m.done.get(receipt.serial,close) if receipt else close
                end=m.done.get(p.serial,close) if p in m.generated else close
                born=p.born
            else:
                ack=peer.ack.get(p,close)
                end=peer.done.get(p,close)
                born=peer.birth.get(p,close)
            c['pass_n']+=1
            c['pass_ok']+=end<close
            c['pass_minute']+=end<close and end-born<=60*S
            c['pass_proof']+=ack<close
    assert c['pass_proof']<=c['pass_ok']<=c['pass_n']<=c['lag_across_n']
    assert c['clients']==CLIENTS and c['samples']==40*CLIENTS
    assert c['alarm_n']==c['urgent_n']==36*16
    assert c['regional_wanted']%LISTENERS==0
    return c


def calendar(a,shapes,tick):
    events=pipe.schedule(a.sync(),shapes,tick)
    if a.plan!='shared':
        return events
    # A single radio can keep one SF9 exchange in the remaining MR gaps.
    # Rotate the three disjoint sets. All other times stay with the cell.
    keep=[]
    for k,r,at,n,w in events:
        if k=='R' and r[0]==9:
            _,up,_,_,pos=r[1][0]
            if pos!=8+tick%3:
                continue
            at=7750000 if up else 8900000
        keep.append((k,r,at,n,w))
    return sorted(keep,key=lambda e:e[2])


def cell(a,seed):
    with t.model(a.case()),patch.object(lc,'timetable',lambda _,s,k:calendar(a,s,k)):
        m=active.build(a,seed)
        assert len(m.cells)==m.case.cells==36 and m.period==6 and m.guard==30000
        assert m.radio.margin==m.radio.rx==0 and m.router.cost==a.case().boards
        with patch.object(lc.frame.packed,'grant_size',active.grant):
            m.run().summary()
        lc.audit(m)
        assert m.stats['samples']==len(m.issued)==len(m.enrolled)*80
        assert len(m.landed)==m.stats['sensor_core']
        return measure(m)


def job(args):
    shape,link,model,seed,cache=args
    key=[shape,link,model,seed]
    if cache:
        prefix='' if model in PLANS else 'overlap2-'
        path=cache/(prefix+'-'.join(map(str,key))+'.json')
        if path.exists():
            saved=json.loads(path.read_text())
            assert saved['key']==key
            return Counter(saved['c'])
    with fixture(shape,link) as graph:
        if model in PLANS:
            c=cell(active.Run('busy2','festival',model,graph),seed)
        else:
            c=comparison(graph,model,seed)
    if cache:
        with path.open('x') as f:
            json.dump(dict(key=key,c=c),f)
    return c


def comparison(graph,model,seed):
    from loracell_overlap import Overlap
    mode,_,variant=model.partition('_')
    a=mesh.Profile(mode,'festival',graph,ideal=variant=='ideal')
    peer=Overlap(a,seed,overlap=0 if variant=='single' else 1/3,routers=variant=='routers')
    peer.run()
    return measure(peer.m,peer)


PLANS=('shared','lean','boost','ridge')
MAIN=('ridge','lean','us','mediumfast','longfast')
CONTROLS=tuple(m+'_'+v for m in MAIN[2:] for v in ('single','ideal','routers')
               if m!='us' or v!='routers')
FIELDS=('all_planned submitted all_delivered all_verified all_ten all_minute dialogs return6 '
        'lag_local_n lag_local_ten lag_local_proof lag_remote_n lag_remote_proof '
        'pass_n pass_minute pass_ok pass_proof samples landed alarm_n alarm_done urgent_n urgent_verified '
        'regional_wanted regional_heard regional60 group_wanted group_heard').split()
MESH=('regional_relays no_progress later_rx listener_dupes relay_dupes cancelled upgrade echo_stop '
      'duplicate_dm duplicate_ack duplicate_goal direct_duplicate terminal_tx other_direct_rx '
      'defer fallback repeat_tx tx_frames relay_tx').split()
CELL=('sample_drops receipt_drops post_drops group_drops retry wifi_fail').split()


def scenarios():
    for shape in SHAPES:
        for link in PASSES:
            for model in MAIN:
                yield shape,link,model
    for link in PASSES:
        for model in ('shared','boost'):
            yield 'uneven',link,model
        for model in CONTROLS:
            yield 'uneven',link,model


def summarize(configs,results,seeds,per_seed):
    cohorts={}
    private={}
    for shape,link,model in configs:
        runs=[next(results) for _ in seeds]
        mode,_,control=model.partition('_')
        network='loracell' if mode in PLANS else 'meshcore' if mode=='us' else 'meshtastic'
        cell=network=='loracell'
        for seed,c in zip(seeds,runs):
            cohort=tuple(c[k] for k in ('all_planned','lag_local_n','lag_remote_n','pass_n','samples',
                                         'alarm_n','urgent_n','group_wanted','regional_wanted'))
            assert cohorts.setdefault((shape,seed),cohort)==cohort
            assert private.setdefault(seed,cohort[:7])==cohort[:7]
            assert c['pass_proof']<=c['pass_ok']<=c['pass_n']
            assert c['all_verified']<=c['all_delivered']<=c['submitted']<=c['all_planned']
            assert c['lag_local_proof']+c['lag_remote_proof']==c['all_verified']
            assert c['all_planned']==6*c['dialogs']
            assert c['later_rx']<=c['regional_heard']<=c['regional_wanted']
            assert c['no_progress']<=c['regional_relays']
        for indices in ([[i] for i in range(len(runs))] if per_seed else [range(len(runs))]):
            group=[runs[i] for i in indices]
            hours=2*len(group)
            row=dict(graph=link,load=shape,network=network,mode=mode,plan=control or 'main',
                     seeds=' '.join(str(seeds[i]) for i in indices),hours=hours,full_hours=2*hours,
                     radios=group[0]['boards'] if cell else 36,clients=CLIENTS,target_h=TARGET)
            row.update({f'leaves{i}':n for i,n in enumerate(SHAPES[shape])})
            for k in FIELDS+MESH+CELL:
                row[k]=None if (cell and k in MESH) or (not cell and k in CELL) else sum(c[k] for c in group)
            row['peak_queue']=max(c['queue_peak'] for c in group) if cell else None
            row['regional_posts']=row['regional_wanted']//LISTENERS
            for k in ('all_planned','submitted','all_delivered','all_verified','pass_n','pass_proof'):
                row[k+'_h']=round(row[k]/hours,3)
            for key,den in (('all_verified','all_planned'),('all_delivered','all_planned'),
                            ('pass_proof','pass_n'),('pass_ok','pass_n'),('pass_minute','pass_n'),
                            ('regional60','regional_wanted'),('regional_heard','regional_wanted'),
                            ('landed','samples'),('alarm_done','alarm_n'),('return6','dialogs')):
                row[key+'_pct']=t.b.pct(row[key],row[den])
            row['license']='CC BY 4.0, Jonathan Yantis'
            yield row


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--cache',type=Path)
    p.add_argument('--seeds',type=int,nargs='+',default=lc.SEEDS)
    p.add_argument('--per-seed',action='store_true')
    args=p.parse_args()
    if not __debug__ or args.workers<1 or len(set(args.seeds))!=len(args.seeds):
        p.error('use assertions, positive worker count and distinct seeds')
    if args.cache:
        args.cache.mkdir(exist_ok=True,parents=True)
    configs=list(scenarios())
    jobs=[(*a,seed,args.cache) for a in configs for seed in args.seeds]
    def report(results):
        t.sp.sb.idle.write(summarize(configs,results,args.seeds,args.per_seed))
    if args.workers==1:
        report(map(job,jobs))
    else:
        with Pool(args.workers,maxtasksperchild=8) as pool:
            report(pool.imap(job,jobs))


if __name__=='__main__':
    main()
