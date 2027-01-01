#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Loss-triggered outer feeder uplinks on the two-pass regional calendar."""
import argparse
from collections import Counter, deque
from dataclasses import dataclass, field
from multiprocessing import Pool
from pathlib import Path
import random
from unittest.mock import patch

import loracell_express as ex
from loracell_express import groups, t, waves

B,S,START,END=waves.B,waves.S,waves.START,waves.END
BASE=('dual','shared','sf9-shared')
PROFILES={
    # strategy, promote at missing ACK percentage, extra receive error, flat RF
    'open':('open',101,0,False),
    'link30':('link',30,0,False),
    'link24':('link',24,0,False),
    'data24':('data',24,0,False),
    'repair24':('repair',24,0,False),
    'group24':('group',24,0,False),
    'split24':('split',24,0,False),
    'data18':('data',18,0,False),
    'data-loss':('data',24,.01,False),
    'data-flat':('data',24,0,True),
}
FIELDS=('selected','links','deaf','sf9_us','sf7_us','sf9_n','sf7_n','status9_us','status7_us',
        'obs','miss','promoted','demoted','row2','row3','row4','row5')
# Two outer uplinks per 10 s. Hold one decision per elapsed hour.
TURNS=720
MIN_SAMPLES=24
HYSTERESIS=6
OFFSET=2*ex.GUARD
SCORE=ex.score
PACK=ex.pack


class Trial(ex.Trial):
    def prepare(self,beat):
        # Sample before the first control transmission of each scored hour.
        if self.tick*B==START:
            self.before=sum(self.air_by_board.values())
        if self.tick*B==END:
            self.steady=sum(self.air_by_board.values())-self.before
        super().prepare(beat)


def score(m):
    result=SCORE(m)
    result['scored_us']=m.steady
    for key in FIELDS:
        result[key]=m.router.measure[key] if isinstance(m.router,Router) else ''
    return result


@dataclass
class Link:
    """Local sender state. One observation per fresh SF7 custody sequence."""
    robust:bool=False
    hour:int=0
    samples:int=0
    missed:int=0
    pending:deque=field(default_factory=deque)

    def update(self,opportunity,pending,threshold):
        # Two scheduled reverse opportunities have passed. Only the local
        # pending map is observable. Never sample a retry or an empty status.
        while self.pending and self.pending[0][0]+2<=opportunity:
            _,seq=self.pending.popleft()
            self.samples+=1
            self.missed+=int(seq in pending)
        hour=opportunity//TURNS
        if hour==self.hour:
            return
        self.hour=hour
        if self.samples>=MIN_SAMPLES:
            limit=threshold-HYSTERESIS if self.robust else threshold
            self.robust=self.missed*100>=self.samples*limit
            observations=self.samples,self.missed
            self.samples=self.missed=0
            return observations


def regional(batch):
    return batch and any(k==t.tr.GROUP and p.topic=='regional' for _,k,_,_,p in batch.items)


def cached(queue,now,cut,c):
    """Share the real packer's single choice between PHY selection and TX."""
    if hasattr(queue,'prepared'):
        batch=queue.prepared
        del queue.prepared
        return batch
    return PACK(queue,now,cut,c)


class Router(ex.Router):
    def __init__(self,m):
        super().__init__(m)
        self.links={i:Link() for i,(x,y) in enumerate(self.edges) if x>=8}
        # Per receiver, kept separate from the sending Link on purpose.
        self.hub=set()
        self.gate=random.Random(m.a.seed+45321)
        self.measure=Counter()
        self.signal=None
        self.discard=False
        self.offset=0

    def parcel_reception(self,sf,batch,width):
        copies,lost=super().parcel_reception(sf,batch,width)
        assert copies*(t.tr.rf(sf,batch.size if batch else 52)+ex.GUARD)+self.offset<=width
        if self.signal is not None and lost<copies:
            self.hub.add(self.signal)
        if self.discard:
            if START<=self.m.tick*B<END:
                self.measure['deaf']+=1
            return copies,copies
        return copies,lost

    def turn(self,role,now,width):
        sf,links=role
        if sf!=9 or links[0][0] not in self.links:
            return super().turn(role,now,width)
        for entry in links:
            self.outer(entry,now,width)

    def observe(self,edge,turn,now,pending,threshold):
        link=self.links[edge]
        previous=link.robust
        evidence=link.update(turn,pending,threshold)
        if turn%TURNS==0:
            self.hub.discard(edge)
            if START<=now<END:
                self.measure['selected']+=link.robust
                self.measure['links']+=1
                self.measure['row'+str(self.edges[edge][0]//4)]+=link.robust
                self.measure['promoted']+=link.robust and not previous
                self.measure['demoted']+=previous and not link.robust
                if evidence:
                    self.measure['obs']+=evidence[0]
                    self.measure['miss']+=evidence[1]
        return link.robust

    def select(self,edge,turn,now,q,robust,mode,error):
        if mode in ('link','split'):
            # The hub starts each hour at SF7. Repeat the lease bit on a
            # fixed rendezvous even if no ordinary status was due.
            if robust:
                if turn%12==0 or turn%TURNS in (2,4,6):
                    q.reports=max(q.reports,1)
                    self.signal=edge
                elif mode=='link' or turn%2==1:
                    self.discard=edge not in self.hub
                    return 9
            return 7
        if mode=='open':
            return 7

        # Listen at SF9 first, then SF7 after silence. Freeze the queue at
        # slot start. Both PHYs deliver at the original reservation end.
        seq=q.custody.seq
        batch=PACK(q,now,now,self.c)
        q.prepared=batch
        retry=batch is not None and seq==q.custody.seq
        # Leave every fourth ordinary data position at SF7 for evidence.
        use=regional(batch) or (mode=='data' and batch and turn%4!=0) or (mode=='repair' and retry)
        if error:
            self.discard=self.gate.random()<error
        if robust and use:
            return 9
        self.offset=OFFSET
        return 7

    def outer(self,entry,now,width):
        edge,up,tx,_,pos=entry
        assert up and tx==0 and width==ex.ROBUST
        q=self.up[edge]
        seq=q.custody.seq
        # Positions 100..103 and 108..111 are the two staggered passes.
        assert 100<=pos<=103 or 108<=pos<=111
        turn=2*(self.m.tick-self.m.first)+int(pos>=108)
        mode,threshold,error,_=self.m.adapt
        robust=self.observe(edge,turn,now,q.custody.pending,threshold)
        sf=self.select(edge,turn,now,q,robust,mode,error)
        before=self.c['up_us']
        super().turn((sf,(entry,)),now,width)
        elapsed=self.c['up_us']-before
        assert not hasattr(q,'prepared')
        if elapsed:
            if seq!=q.custody.seq and sf==7:
                self.links[edge].pending.append((turn,seq))
            if START<=now<END:
                self.measure['sf9_us' if sf==9 else 'sf7_us']+=elapsed
                self.measure['sf9_n' if sf==9 else 'sf7_n']+=1
                if elapsed==t.tr.rf(sf,52):
                    self.measure['status9_us' if sf==9 else 'status7_us']+=elapsed
        self.signal=None
        self.discard=False
        self.offset=0


def trial(args):
    mode,graph,load,members,seed=args
    with patch.object(ex,'Trial',Trial),patch.object(ex,'score',score):
        if mode in BASE:
            return ex.trial(args)
        profile=PROFILES[mode]
        reference='sf9-flat' if profile[3] else 'sf9-shared'
        with patch.object(ex,'Router',Router),patch.object(Trial,'adapt',profile,create=True), \
                patch.object(ex,'pack',cached):
            row=ex.trial((reference,graph,load,members,seed))
        row['calendar']=mode
        return row


def check(rows):
    """Airtime savings require the same graph, seed and offered traffic."""
    by_trial={}
    for row in rows:
        key=tuple(row[k] for k in ('load','members','graph','seed'))
        mode=row['calendar']
        if mode not in BASE and mode not in PROFILES:
            raise ValueError(f'Unknown profile {mode}')
        if mode in by_trial.setdefault(key,{}):
            raise ValueError(f'Duplicate trial {key} {mode}')
        by_trial[key][mode]=row
        if not 0<int(row['scored_us'])<=int(row['tx_us']):
            raise ValueError('Invalid scored airtime')
        if mode in BASE:
            continue
        n={k:int(row[k]) for k in FIELDS}
        if (min(n.values())<0 or n['links']!=16*int(row['scored_hours']) or
                n['selected']!=sum(n['row'+str(i)] for i in range(2,6)) or n['selected']>n['links'] or
                n['miss']>n['obs'] or n['sf7_us']+n['sf9_us']>int(row['scored_us']) or
                n['status9_us']>n['sf9_us'] or n['status7_us']>n['sf7_us']):
            raise ValueError('Inconsistent feeder counters')
        if PROFILES[mode][0] not in ('link','split') and n['status9_us']:
            raise ValueError('Empty robust status outside link profiles')
    for key,same in by_trial.items():
        if not set(BASE).issubset(same):
            raise ValueError(f'Missing paired reference for {key}')
    return by_trial


def summarize(rows):
    by_trial=check(rows)
    for result in ex.summarize(rows):
        mode=result['calendar']
        same=[bundle for key,bundle in by_trial.items()
              if key[:2]==(result['load'],result['members']) and mode in bundle]
        def total(k,profile=mode):
            return sum(int(bundle[profile][k]) for bundle in same)
        for k,ref in (('tx_us','full'),('scored_us','steady')):
            base=total(k,'dual')
            high=total(k,'sf9-shared')
            result[ref+'_over_pct']=round(100*(total(k)-base)/base,4)
            result[ref+'_saved_pct']=round(100*(high-total(k))/(high-base),4) if high>base else ''
        for k in ('scored','sf9','sf7','status9','status7'):
            result[k+'_s_h']=round(total(k+'_us')/(S*result['hours']),4) if k=='scored' or mode not in BASE else ''
        result['active_links']=round(total('selected')/result['hours'],3) if mode not in BASE else ''
        result['deaf']=total('deaf') if mode not in BASE else ''
        yield result


def main(argv=None):
    cli=argparse.ArgumentParser(prog='simulate.py feeders',description=__doc__,
        epilog='Includes dual, shared and sf9-shared controls. See docs/loracell-adapt/findings.md.')
    cli.add_argument('output',type=Path)
    cli.add_argument('--summary',type=Path)
    cli.add_argument('--modes',nargs='+',choices=tuple(PROFILES),default=['link30','data24'])
    cli.add_argument('--loads',nargs='+',choices=('eighth','half','event','plus'),default=['eighth'])
    cli.add_argument('--members',type=int,nargs='+',choices=(24,104),default=[24,104])
    cli.add_argument('--graphs',nargs='+',choices=('star','line','ring'),default=['ring'])
    cli.add_argument('--seeds',nargs='+',type=int,default=[61305])
    cli.add_argument('--workers',type=int,default=4)
    a=cli.parse_args(argv)
    if not __debug__ or a.workers<1:
        cli.error('Positive worker count and assertions required')
    files=[p.resolve() for p in (a.output,a.summary) if p]
    if len(set(files))!=len(files) or any(p.exists() or not p.parent.is_dir() for p in files):
        cli.error('Choose distinct new files in existing directories')
    jobs=[(mode,g,l,n,s) for s in a.seeds for l in a.loads for g in a.graphs
          for n in a.members for mode in (*BASE,*a.modes)]
    if len(set(jobs))!=len(jobs):
        cli.error('Select each option once')
    with Pool(min(a.workers,len(jobs)),maxtasksperchild=8) as pool:
        rows=pool.map(trial,jobs,chunksize=1)
    summary=list(summarize(rows))
    groups.write_csv(a.output,rows)
    if a.summary:
        groups.write_csv(a.summary,summary)
    print('Profile      Load     Members    By 10s   DM proof   Alarm     TX s/h    Extra TX saved')
    for r in summary:
        print(f"{r['calendar']:<13}{r['load']:<8}{r['members']:>7}   "+
              ' '.join(f'{r[k]:>7.3f}%' for k in ('reach10','proof','critical'))+
              f"  {r['scored_s_h']:>8.1f}   {r['steady_saved_pct']}%")


if __name__=='__main__':
    main()
