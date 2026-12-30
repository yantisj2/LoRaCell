#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Radio-count controls for the same 24 sites, 416 clients and LoRa-only paths."""
from argparse import ArgumentParser
from collections import Counter, deque
from dataclasses import dataclass
import heapq
import json
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

from loracell_assigned import LEVELS, GRAPHS, active, lc, t, pipe, output
from loracell_overload import DEMAND
from loracell_reliability import Selective
from loracell_regional import Meter, Ledger, sr, CORE, FEEDER

@dataclass(frozen=True)
class Fleet(t.Case):
    def __post_init__(self):
        assert self.plan in ('single','faster','expanded') and self.graph in GRAPHS and self.load in LEVELS

    @property
    def lanes(self):
        return {'single':1,'faster':2,'expanded':3}[self.plan]

    @property
    def dual(self):
        return () if self.plan=='single' else (1,)

    def radios_at(self,i):
        if self.plan=='single':
            return 1
        if self.plan=='faster':
            return 3 if i<4 else 2 if i<8 else 1
        return 5 if i<4 else 3 if i<8 else 1

    @property
    def boards(self):
        return sum(self.radios_at(i) for i in t.PARENT)

    def feeders(self,tick,pair):
        if self.plan=='single':
            yield from super().feeders(tick,pair)
        else:
            for h in t.HUBS:
                for lane in range(self.lanes):
                    # Share radio 0 with MR access only during its unused SR turns.
                    row=((2*tick+pair)*self.lanes+lane)%4
                    yield 4*(1+row)+h,lane


def expand(case,events):
    # Same six or twelve disjoint backbone rounds irrespective of endpoint count.
    # Nine exchanges per town link. The 36-board control uses existing spaces
    # on hub board 1. With 48 boards the SF9 feeder is on hub board 3.
    def pair(at,entries):
        events.append(('R',(9,tuple(entries)),at,1,t.tr.rf(9,216)+sr.GUARD))
    feeder=1 if case.plan=='faster' else 3
    for j,at in enumerate(FEEDER):
        pair(at,((i-4,j%2==0,1,feeder,20+j) for i in case.upgraded))
    core=case.radios_at(0)-1
    rounds=t.ROUNDS[case.graph]
    for j,at in enumerate(CORE):
        edges=rounds[j//2%len(rounds)]
        pair(at,((t.links(case).index(edge),j%2==0,core,core,40+j) for edge in edges))


class Expanded(Selective):
    """Add a second private downlink carrier for half the town clients.

    Both sets use the primary for control, uplinks and three common downlink
    windows. In six private windows every client tunes to exactly one radio.
    A receipt still uses a full assigned uplink. There is no extra client RX.
    """
    common=(2,5,7)
    side_board=2
    meter_boards=False

    def install(self):
        super().install()
        self.parallel=self.test.plan=='expanded'
        self.side_users={i:set(sorted(self.talkers[i])[1::2]) for i in self.hot}
        self.secondary=False
        self.previous=Counter()
        self.windows=deque()
        self.window_totals=Counter()
        self.board_peak=self.combined_peak=0

    def finish_beat(self):
        # Each board has its own 361-beat rolling TX budget. Preserve the
        # separate sum at a physical site for the historical peak_site column.
        delta=self.air_by_board-self.previous
        self.previous=self.air_by_board.copy()
        if len(self.windows)==361:
            self.window_totals.subtract(self.windows.popleft())
        self.windows.append(delta)
        self.window_totals.update(delta)
        sites=Counter()
        for (i,k),cost in self.window_totals.items():
            sites[i]+=cost
            self.board_peak=max(self.board_peak,cost)
        self.combined_peak=max(self.combined_peak,max(sites.values(),default=0))
        assert self.board_peak<=t.H//2

    def prepare(self,beat):
        if (self.parallel or self.meter_boards) and self.tick>self.first:
            self.finish_beat()
        super().prepare(beat)

    def run(self):
        super().run()
        if self.parallel or self.meter_boards:
            self.finish_beat()
            assert self.peak<=self.combined_peak
            self.peak=self.combined_peak
        return self

    def tx(self,i,us,key):
        super().tx(i,us,key)
        if key=='down' and self.secondary:
            self.air_by_board[i,0]-=us
            self.air_by_board[i,self.side_board]+=us
        if (self.parallel or self.meter_boards) and (key=='relay' or (key=='down' and self.secondary)):
            # The inherited site counter only covers primary access here.
            # Ledger already charges each relay on its actual transmitter.
            self.air[i]-=us
            assert self.air[i]>=0

    def send_down(self,i,now,width,center,robust=False):
        if (not self.parallel or i not in self.hot or
                self.dl_pos['SR',now%t.B] in self.common):
            return super().send_down(i,now,width,center,robust)
        # Partition real jobs before either transmission. Clients and messages
        # are disjoint, including any retry requested by a prior downlink.
        queues=(self.dl,self.scheduled,self.robust_dl)
        split=[([],[],[]) for _ in queues]
        for index,queue in enumerate(queues):
            for item in queue[i]:
                p=item[-1].post
                due=item[0 if index==0 else 1]
                lane=2
                if p.topic in lc.sb.PRIVATE:
                    lane=int(p.targets[i][0] in self.side_users[i])
                    if lane and due>now-12000:
                        lane=2
                split[index][lane].append(item)
        tick,offset=divmod(now,sr.site.QUANTUM)
        second=sr.site.channel(i,tick,offset+width>sr.site.QUANTUM)
        assert second!=center
        for lane,freq in enumerate((center,second)):
            if lane and (not any(x[1] for x in split)
                         or self.router.local(now-12000,now,self.side_board,i) is None):
                continue
            self.secondary=bool(lane)
            for queue,parts in zip(queues,split):
                queue[i]=parts[lane]
                heapq.heapify(queue[i])
            super().send_down(i,now,width,freq,robust)
        self.secondary=False
        for queue,parts in zip(queues,split):
            queue[i]=parts[0]+parts[1]+parts[2]
            heapq.heapify(queue[i])


def calendar(run,shapes,tick):
    case=run.case()
    events=[]
    for k,r,at,n,w in pipe.schedule(run.sync(),shapes,tick):
        if k=='R' and r[0]==9:
            if run.plan!='single':
                continue
            # Reuse the two unoccupied MR windows in the one-board pass model.
            # Rotate over this topology's disjoint link sets, including the
            # two-round line and ring. Both endpoints are on board zero.
            _,up,_,_,pos=r[1][0]
            if pos!=8+tick%len(t.ROUNDS[run.graph]):
                continue
            at=7750000 if up else 8900000
        events.append((k,r,at,n,w))
    if run.plan!='single':
        expand(case,events)
    return sorted(events,key=lambda e:e[2])


def simulate(run,seed,beats=None):
    single=run.plan=='single'
    a=active.Run('busy2',run.load,run.plan,run.graph)
    with t.model(a.case()),patch.object(lc,'timetable',lambda _,s,k:calendar(a,s,k)),patch.object(pipe,'Router',Ledger):
        with patch.object(active,'Trial',Meter if single else Expanded):
            m=active.build(a,seed)
        if not single:
            m.install()
        assert len(m.air_by_board)==a.case().boards=={'single':24,'faster':36,'expanded':48}[run.plan]
        assert m.guard==30000 and m.period==6 and m.radio.rx==m.radio.margin==0
        if beats:
            m.stop=m.first+beats
        with patch.object(lc.frame.packed,'grant_size',active.grant if single else m.grant):
            m.run().summary()
        lc.audit(m)
        if beats:
            return m
        assert len(m.issued)==m.stats['samples']==416*80
        assert len(m.landed)==m.stats['sensor_core']
        assert len(m.groups)*6==4*a.case().target
        assert max(m.air_by_board.values())<=2*t.H
        return pipe.score(m)


def job(args):
    run,seed,cache=args
    with patch.dict(t.LOADS,LEVELS),patch.object(t,'Case',Fleet):
        if cache:
            path=cache/f'{run.plan}-{run.graph}-{run.load}-{seed}.json'
            if path.exists():
                row=json.loads(path.read_text())
                assert row['run']==vars(run) and row['seed']==seed
                return row
        row=dict(run=vars(run),case=vars(run.case()),seed=seed,c=simulate(run,seed))
        if cache:
            with path.open('x') as f:
                json.dump(row,f)
        return row


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--per-seed',type=Path)
    p.add_argument('--cache',type=Path,help='fresh directory or same revision only')
    p.add_argument('--levels',nargs='+',choices=LEVELS,default=list(DEMAND))
    p.add_argument('--graphs',nargs='+',choices=GRAPHS,default=GRAPHS)
    p.add_argument('--plans',nargs='+',choices=('single','faster','expanded'),default=['single','expanded'])
    args=p.parse_args()
    if not __debug__ or args.workers<1:
        p.error('use assertions and positive workers')
    if args.cache:
        args.cache.mkdir(exist_ok=True,parents=True)
    seeds=lc.SEEDS[:4]
    with patch.dict(t.LOADS,LEVELS),patch.object(t,'Case',Fleet):
        runs=[pipe.Run('busy2' if plan=='single' else 'selective',level,plan,g)
              for level in args.levels for g in args.graphs for plan in args.plans]
        jobs=[(run,s,args.cache) for run in runs for s in seeds]
        with Pool(args.workers,maxtasksperchild=8) as pool:
            output(runs,pool.imap(job,jobs,chunksize=1),seeds,args.per_seed)


if __name__=='__main__':
    main()
