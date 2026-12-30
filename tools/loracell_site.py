#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation tables CC BY 4.0.
"""Two busy venues with co-located SR cells, local Wi-Fi and matched LoRa trunks."""
import argparse
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
import json
from multiprocessing import Pool
from pathlib import Path
import random
from unittest.mock import patch

import loracell_active as active
from loracell_active import t,pipe,lc,tr,B,H,S,START,END,b
from loracell_overlap import Overlap,mesh

OLD_CASE=t.nr.Case
DEMAND=lc.load.demand
CHECK=t.check
POPULATION=t.population
# Per physical site. Each trunk lane has a matching board in the other area.
@dataclass(frozen=True)
class Setup:
    cells:int
    lanes:int
    pairs:int=1
    clients:int=96
    rate:int=4800
    mode:str='cell'

    def __post_init__(self):
        assert self.cells in (1,2,4) and self.clients%self.cells==0
        assert self.clients//self.cells<=96 and 1<=self.pairs<=6
        assert 0<=self.lanes<=4 and (self.mode=='cell')==bool(self.lanes)
        assert self.mode=='cell' or self.cells==1
        assert self.rate%30==0

    @property
    def graph(self):
        return 'venue'+str(self.cells)+'x'+str(self.lanes)+'x'+str(self.pairs)


def traffic(a):
    def generate(m,rates,local,rng):
        # Exactly 70% same-area demand over the four-hour input trace.
        for area in (0,1):
            count=a.rate*4//6
            yield from [(area,area)]*(7*count//10)
            yield from [(area,1-area)]*(3*count//10)
    return generate


def pair_by_area(m,rates,pattern,participants):
    # Draw users over the entire venue, not just one serving cell.
    people=[sum(participants[i::2],[]) for i in range(2)]
    DEMAND(m,rates,pattern,people)
    for batch in m.traffic.values():
        for p in batch:
            if p.topic=='local' and m.home[p.sender]!=next(iter(p.targets)):
                p.topic='routed'


def population(_):
    with patch.object(t,'HUBS',()):
        return POPULATION(None)


class LocalRouter(pipe.Router):
    def __init__(self,m):
        super().__init__(m)
        self.floor=0
        self.draws={(e,d):random.Random(m.a.seed*200000+e*2+d)
                    for e in range(len(self.edges)) for d in (0,1)}
        self.sequence=Counter()

    def forward(self,site,at,kind,expiry,targets,body):
        remote=[]
        for dst in targets:
            if dst%2!=site%2:
                remote.append(dst)
                continue
            ready=at
            if dst!=site:
                ready=self.local(at,min(at+100000,expiry),1,site%2)
                self.c['intra_ip']+=1
            if ready is not None:
                super().forward(dst,ready,kind,expiry,(dst,),body)
        if remote and at<min(expiry,self.end):
            # One branch over RF even when several destination cells subscribe.
            area=site%2
            lane=self.sequence[area]%len(self.edges)
            self.sequence[area]+=1
            (self.up if area==0 else self.down)[lane].put((at,kind,expiry,tuple(remote),body),self.c)

    def deliver(self,item,up,i,at):
        if START<=at<END:
            self.incidence.update((0,1))
        _,kind,expiry,targets,body=item
        # send() has already staged the received packet on the destination LAN.
        for dst in targets:
            assert dst%2==int(up)
            super().forward(dst,at,kind,expiry,(dst,),body)


def calendar(a,run,shapes,tick):
    events=pipe.schedule(run.sync(),shapes,tick)
    out=[]
    for k,r,at,n,w in events:
        if k=='R' and r[0]==9:
            _,up,_,_,pos=r[1][0]
            # Use the same pair times on every lane. No free extra turns
            # when adding access radios. More turns are a separate control.
            if pos-8 not in {j*6//a.pairs for j in range(a.pairs)}:
                continue
            r=(9,tuple((j,up,j+1,j+1,pos) for j in range(a.lanes)))
        out.append((k,r,at,n,w))
    return out


@contextmanager
def venue(a):
    parent={i:i%2 for i in range(2*a.cells)}
    edges=((0,1),)*max(1,a.lanes)

    @dataclass(frozen=True)
    class Case(t.Case):
        def __post_init__(self):
            assert self.graph==a.graph

        def clients_at(self,i):
            return a.clients//a.cells

        def publication_clock(self,rng,seed):
            return random.Random(seed+90317)

        @property
        def boards(self):
            return 2*(a.cells+a.lanes)

        def radios_at(self,i):
            return 1+(a.lanes if i<2 else 0)

        def feeders(self,tick,pair):
            return ()

    def check(case,events):
        with patch.object(t,'HUBS',()):
            return CHECK(case,events)

    def layout(case):
        return ((0,1),parent,edges,case.boards)

    with patch.multiple(t,Case=Case,HUBS=(0,1),ORDER=(),PARENT=parent,layout=layout,
                        population=population,placement=lambda a,i:0,flows=lambda _:traffic(a),
                        check=check,erasure=lambda *args:9), \
         patch.dict(t.ROUNDS,{a.graph:(edges,)}),patch.object(lc.load,'demand',pair_by_area), \
         patch.object(t.nr,'Case',lambda mode:OLD_CASE('off',episodes=8//a.cells)), \
         patch.object(t.Towers,'events_setup',event_setup(a)), \
         patch.object(active,'population',population),patch.object(pipe,'Router',LocalRouter), \
         patch.object(mesh,'CLIENT',2):
        yield


def event_setup(a):
    setup=t.Towers.events_setup
    return lambda m,mode,n:setup(m,mode,8//a.cells)


def trial(a,seed):
    if a.mode=="cell":
        certify(a.cells,a.lanes,a.pairs)
    with venue(a):
        if a.mode!='cell':
            peer=Overlap(mesh.Profile(a.mode,'event',a.graph),seed,overlap=0)
            peer.run()
            return score(peer.m,peer)
        run=active.Run('busy2','event','split',a.graph)
        with t.model(run.case()),patch.object(lc,'timetable',lambda _,s,k:calendar(a,run,s,k)):
            m=active.build(run,seed)
            assert m.guard==30000 and m.radio.rx==m.radio.margin==0
            with patch.object(lc.frame.packed,'grant_size',active.grant):
                m.run().summary()
            lc.audit(m)
            assert m.stats['samples']==len(m.issued)==len(m.enrolled)*80
            assert len(m.landed)==m.stats['sensor_core']
            return score(m)


def score(m,peer=None):
    c=pipe.score(m,peer)
    for group in m.groups:
        if not START<=group[0].born<END:
            continue
        close=group[0].born+H
        for p in group:
            x=m.home[p.sender]
            y=next(iter(p.targets))
            route='bridge' if x%2!=y%2 else 'lan' if x!=y else 'same'
            if peer:
                born=peer.birth.get(p,close)
                ack=peer.ack.get(p,close)
                end=peer.done.get(p,close)
            else:
                born=p.born
                reply=m.receipts.get(p)
                ack=m.done.get(reply.serial,close) if reply else close
                end=m.done.get(p.serial,close) if p in m.generated else close
            for prefix in ([route,'area'] if route!='bridge' else [route]):
                c[prefix+'_n']+=1
                c[prefix+'_ten']+=end<close and end-born<=10*S
                c[prefix+'_ok']+=end<close
                c[prefix+'_proof']+=ack<close
    assert c['area_n']+c['bridge_n']==c['all_planned']
    assert c['area_proof']+c['bridge_proof']==c['all_verified']
    assert c['same_proof']+c['lan_proof']==c['area_proof']
    assert c['samples']==len(m.enrolled)*40 and c['urgent_n']==c['alarm_n']==32
    if not peer:
        c.update({key:m.router.c[key] for key in ('bus_tries','bus_missed','bus_retries','intra_ip')})
    return c


def configurations():
    # Fixed heavy demand. More pairs per beat is an alternative when the
    # existing link has spare time. Radio totals always include both ends.
    for cells,lanes,pairs in ((1,1,1),(2,1,1),(4,1,1),(1,3,1),(2,3,1),(4,3,1),
                             (1,1,3),(2,1,3),(4,1,3),(4,1,6),(4,4,1)):
        yield Setup(cells,lanes,pairs)
    for mode in ('us','mediumfast','longfast'):
        yield Setup(1,0,mode=mode)
    # Double clients and demand together. Keep the same four access radios.
    for lanes,pairs in ((3,1),(3,2),(4,2)):
        yield Setup(4,lanes,pairs,192,9600)
    # Check cross-site delivery on the same paths outside saturation.
    for mode in ('cell','us','mediumfast','longfast'):
        yield Setup(1,int(mode=='cell'),clients=24,rate=300,mode=mode)


def job(args):
    a,seed,cache=args
    if cache:
        filename='-'.join(map(str,(*vars(a).values(),seed)))+'.json'
        path=cache/filename
        if path.exists():
            r=json.loads(path.read_text())
            assert r['setup']==vars(a) and r['seed']==seed
            return Counter(r['c'])
    c=trial(a,seed)
    if cache:
        with path.open('x') as f:
            json.dump(dict(setup=vars(a),seed=seed,c=c),f)
    return c


# Offline frequency allocation layer for the two-site fixture only. Confirm
# that *every* legal tuned interval fits, even if all cells are busy at once.
# These logical indices replace independent per-site center choices. In-cell
# collisions and the existing loss/coverage draws are unchanged.
QUANTUM=400000
dwell=b.profiles.qk_dwell
ORDER=tuple(dwell.rank(b'public-two-venue-fixture',b'venues',0))


def channel(lane,tick,spans=False,trunk=False):
    # Ordinary windows fit within a 400 ms interval. A window straddling
    # its boundary gets a separate carrier for its entire duration. A
    # backhaul lane has at most one start per interval, even in both directions.
    assert (0<=lane<4 if trunk else 0<=lane<8)
    offset=25+2*lane if trunk else 9+2*lane if spans else lane
    return ORDER[(tick+offset)%len(ORDER)]


@lru_cache(None)
def certify(cells,lanes,pairs):
    assert len(set(ORDER))==32 and min(y-x for x,y in zip(sorted(ORDER),sorted(ORDER)[1:]))>=2
    times=[start+direction for j,start in enumerate(pipe.CORE_STARTS)
           if j in {k*6//pairs for k in range(pairs)} for direction in (0,405000)]
    assert min(y-x for x,y in zip(times,times[1:]+[B+times[0]]))>=QUANTUM
    assert tr.rf(9,216)<=QUANTUM
    def carriers(tick):
        carry=[channel(i,tick,True) for i in range(cells*2)]
        carry.extend(channel(i,tick,trunk=True) for i in range(lanes))
        return [channel(i,tick) for i in range(cells*2)],carry
    peak=0
    for j in range(len(ORDER)):
        # Any earlier transmission still on the air had to cross the last
        # boundary. Bursts cannot extend across two boundaries. Reserve even
        # mutually exclusive choices so the proof needs no packet trace.
        inside,cross=carriers(j)
        previous=carriers(j-1)[1]
        all_choices=inside+cross+previous
        assert len(all_choices)==len(set(all_choices))
        peak=max(peak,len(all_choices))
    return peak


def report(configs,seeds,results,individual):
    paired={}
    for a in configs:
        runs=[next(results) for _ in seeds]
        cell=a.mode=='cell'
        for seed,c in zip(seeds,runs):
            cohort=tuple(c[k] for k in ('area_n','bridge_n','samples','alarm_n','urgent_n',
                                        'regional_wanted','group_wanted','clients'))
            assert paired.setdefault((a.clients,seed),cohort)==cohort
            assert c['clients']==2*a.clients and c['regional_wanted']%(a.clients//2-1)==0
            assert c['all_verified']<=c['all_delivered']<=c['submitted']<=c['all_planned']
        for ix in ([[j] for j in range(len(seeds))] if individual else [range(len(seeds))]):
            hours=len(ix)*2
            row=dict(mode=a.mode,network='loracell' if cell else 'meshcore' if a.mode=='us' else 'meshtastic',
                     clients=2*a.clients,radios_per_site=a.cells+a.lanes,
                     cells=a.cells if cell else None,lanes=a.lanes if cell else None,
                     pairs=a.pairs if cell else None,target_h=2*a.rate,seeds=' '.join(str(seeds[i]) for i in ix),
                     hours=hours,full_hours=hours*2,channel_positions=certify(a.cells,a.lanes,a.pairs) if cell else None,
                     overlap_conflicts=0 if cell else None)
            keys=('all_planned submitted all_delivered all_verified all_ten all_minute dialogs return6 '
                  'regional_wanted regional_heard regional60 samples landed alarm_n alarm_done').split()
            keys+=[scope+'_'+k for scope in ('area','same','lan','bridge') for k in ('n','ok','proof','ten')]
            for k in keys:
                row[k]=sum(runs[i][k] for i in ix)
            for k in ('intra_ip','bus_tries','bus_missed','bus_retries','post_drops','receipt_drops','retry'):
                row[k]=sum(runs[i][k] for i in ix) if cell else None
            for k in ('all_planned','all_delivered','all_verified','area_n','area_proof','lan_proof','bridge_n','bridge_proof'):
                row[k+'_h']=round(row[k]/hours,3)
            for key,den in (('all_verified','all_planned'),('area_proof','area_n'),('bridge_proof','bridge_n'),
                            ('area_ten','area_n'),('regional60','regional_wanted'),('return6','dialogs'),
                            ('landed','samples'),('alarm_done','alarm_n')):
                row[key+'_pct']=b.pct(row[key],row[den])
            row['license']='CC BY 4.0, Jonathan Yantis'
            yield row


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seeds',type=int,nargs='+',default=lc.SEEDS)
    parser.add_argument('--cache',type=Path)
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--per-seed',action='store_true')
    args=parser.parse_args()
    if not __debug__ or args.workers<1 or len(set(args.seeds))!=len(args.seeds):
        parser.error('use assertions, distinct seeds and positive worker count')
    if args.cache:
        args.cache.mkdir(parents=True,exist_ok=True)
    configs=list(configurations())
    jobs=[(a,s,args.cache) for a in configs for s in args.seeds]
    def collect(results):
        t.sp.sb.idle.write(report(configs,args.seeds,results,args.per_seed))
    if args.workers==1:
        collect(map(job,jobs))
    else:
        with Pool(args.workers,maxtasksperchild=6) as pool:
            collect(pool.imap(job,jobs))


if __name__=='__main__':
    main()
