#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Book SF7 and SF9 feeder appointments before seeing a packet."""
from unittest.mock import patch

import loracell_adapt as a
from loracell_adapt import ex, t, waves, START, END, TURNS, PACK
from loracell_express import GUARD, ACCESS, ROBUST, UPLINK

BASE_TURN=ex.Router.turn
LAYOUT=ex.layout
ADAPT=a.Router
SCORE=a.score
STATUS=t.tr.rf(7,52)+GUARD
SHORT=t.tr.rf(7,104)+GUARD
BLOCK=STATUS+ROBUST
GROW=ACCESS+2*BLOCK-2*UPLINK
MODES=('book','halfbook','lease','lost','bare','fixed','renew','wide','wide-loss','paced','paced-loss')
METRICS=('scheduled9','sent9','anchor','large','request','late','muted','unmatched')


def layout(m):
    """Move both launches together. Exchange a downlink pair during the opposite uplink."""
    events,old=LAYOUT(m)
    starts=[x for k,r,x,n,w in events if k=='R' and r[:2]==('launch','SR') and r[3]==0]
    assert len(starts)==2
    def shift(x):
        return x+GROW*sum(x>=at+2*UPLINK for at in starts)
    # Use the idle gap before town collection on the three tight endings.
    town=[(x,w) for k,r,x,n,w in events if k=='R' and r[0]=='town' and r[2][0]=='local-d']
    last,width=town[-1]
    relocate=shift(last)+width>waves.END_US
    early=town[0][0]+town[0][1]
    out=[]
    pos={}
    for k,r,x,n,w in events:
        y=shift(x)
        if k=='R':
            if r[:2]==('launch','SR'):
                y=shift(starts[r[2]//2])
            elif r[0]=='part':
                y=shift(starts[r[3]//2])+ACCESS+(1-r[2])*BLOCK
                assert n*w<=BLOCK
            elif r[0]==9 and r[1][0][0]<20:
                _,up,_,_,index=r[1][0]
                assert up and w==ROBUST
                y=shift(starts[(index-100)//8])+ACCESS+((index-100)%8//2)*BLOCK
                w=BLOCK
            elif relocate and r[0]=='town' and x==last:
                y=early
        if k in ('D','F') or (k=='R' and r[0] in ('part','local-d')):
            band=r[1] if k=='R' else r
            for j in range(n):
                key=(band,x+j*w)
                if key in old:
                    pos[band,y+j*w]=old[key]
        out.append((k,r,y,n,w))
    assert len(pos)==len(old)
    out.sort(key=lambda item:item[2])
    ex.validate(m,out,m.frame['start_us'],waves.ORIGINAL(m)[0])
    return out,pos


def calendar(mode,turn):
    """Only the absolute position and the configured pattern set the windows."""
    if mode=='bare':
        return 'base'
    period={'halfbook':2,'wide':12,'wide-loss':12}.get(mode,4)
    if mode!='fixed' and turn%period==0:
        return 'anchor'
    if mode in ('book','halfbook','fixed'):
        return 'split'
    return 'lease'


def request(mode,turn,empty):
    """Signalling resets hourly. No receiver feedback needed to repeat the bit."""
    forced=turn%12==0
    repeat=empty and mode in ('renew','wide','wide-loss')
    blocked=mode in ('lost','wide-loss') and turn%TURNS<12
    return (forced or repeat) and not blocked


class Router(ADAPT):
    def outer(self,entry,now,width):
        edge,up,tx,_,pos=entry
        assert up and tx==0 and width==BLOCK
        assert 100<=pos<=103 or 108<=pos<=111
        turn=2*(self.m.tick-self.m.first)+int(pos>=108)
        mode=self.m.adapt[0]
        q=self.up[edge]
        seq=q.custody.seq
        weak=self.observe(edge,turn,now,q.custody.pending,24)
        scored=START<=now<END
        c=self.measure
        leased=mode in ('lease','lost','renew','wide','wide-loss')
        plan=calendar(mode,turn)
        anchor=plan in ('anchor','base')
        if leased and anchor and weak and turn%12==0:
            q.reports=max(q.reports,1)
            if scored:
                c['request']+=1
                c['muted']+=int(not request(mode,turn,False))
        batch=PACK(q,now,now,self.c)
        q.prepared=batch
        if plan!='split':
            # Dedicated short SF7 status, then a full payload appointment.
            if leased and weak and request(mode,turn,not batch):
                # Refresh the request passively on existing cheap status frames.
                self.signal=edge
            robust=not anchor and weak
            rx9=not anchor and edge in self.hub
            sf=9 if batch and robust else 7
            span=ROBUST if batch else STATUS
            self.discard=bool(batch and robust!=rx9)
            paired=True
        else:
            # Both sides know these boundaries. Full SF7 followed by compact SF9.
            rx9=True
            fits=batch and t.tr.rf(9,batch.size)+GUARD<=BLOCK-SHORT
            prefer=turn%4!=0 or mode!='fixed' or a.regional(batch)
            sf=9 if weak and fits and prefer else 7
            span=BLOCK-SHORT if sf==9 else SHORT
            paired=False
            if scored and weak and batch and not fits:
                c['large']+=1
        if scored:
            c['scheduled9']+=rx9
            c['anchor']+=anchor
            c['unmatched']+=self.discard
        self.paired=paired
        self.span=span
        before=self.c['up_us']
        # Use the original end-of-block custody cutoff even for the early frame.
        BASE_TURN(self,(sf,(entry,)),now,width)
        elapsed=self.c['up_us']-before
        assert not hasattr(q,'prepared') and elapsed+GUARD<=span
        if elapsed:
            if seq!=q.custody.seq and sf==7:
                self.links[edge].pending.append((turn,seq))
            if scored:
                c['sf9_us' if sf==9 else 'sf7_us']+=elapsed
                c['sf9_n' if sf==9 else 'sf7_n']+=1
                if not batch:
                    assert sf==7
                    c['status7_us']+=elapsed
                if sf==9:
                    c['sent9']+=1
                if leased and weak and edge not in self.hub:
                    c['late']+=1
        self.signal=None
        self.discard=False
        self.paired=True

    def parcel_reception(self,sf,batch,width):
        if not getattr(self,'paired',True):
            assert t.tr.rf(sf,batch.size if batch else 52)+GUARD<=self.span
            return 1,int(self.noise.randrange(100)<self.a.loss)
        return super().parcel_reception(sf,batch,width)


def defer_status(q,rev,now):
    # The first two reports after a newly decoded packet go immediately.
    # Defer a standalone third or fourth copy only. Never suppress a heartbeat.
    return (not rev.custody.dirty and 0<q.reports<=2 and now-q.last<60*waves.S)


class Paced(ADAPT):
    """Retain the original 202 ms positions and hourly link24 agreement."""
    mute_first=False

    def select(self,edge,turn,now,q,robust,mode,error):
        sf=super().select(edge,turn,now,q,robust,mode,error)
        mute=self.mute_first and turn%TURNS<12 and self.signal is not None
        if START<=now<END:
            self.measure['muted']+=int(mute)
            self.measure['anchor']+=int(turn%12==0 or turn%TURNS in (2,4,6))
            self.measure['scheduled9']+=sf==9 and edge in self.hub
            self.measure['request']+=self.signal is not None
        if mute:
            self.signal=None
        return sf

    def send(self,i,radio,up,now,width,sf,ends=None):
        if up and i in self.links and sf==9:
            q=self.up[i]
            if defer_status(q,self.down[i],now):
                q.prepared=PACK(q,now,now,self.c)
                if not q.prepared:
                    del q.prepared
                    return
        super().send(i,radio,up,now,width,sf,ends)


def profile(mode):
    return ('link' if mode.startswith('paced') else mode,24,0,False)


def score(m):
    row=SCORE(m)
    row.update({key:m.router.measure[key] for key in METRICS})
    if isinstance(m.router,Paced):
        row['sent9']=row['sf9_n']
        row['unmatched']=row['deaf']
    return row


def trial(args):
    mode=args[0]
    assert mode in MODES
    schedule,router=(LAYOUT,Paced) if mode.startswith('paced') else (layout,Router)
    with patch.object(Paced,'mute_first',mode=='paced-loss'),patch.object(ex,'layout',schedule), \
            patch.object(a,'score',score),patch.object(a,'Router',router), \
            patch.dict(a.PROFILES,{mode:profile(mode)}):
        return a.trial(args)


REFERENCES=(*a.BASE,'data24')
SOURCES=('runs.csv','hold.csv')


def key(r):
    return tuple(r[k] for k in ('calendar','graph','load'))+(int(r['members']),int(r['seed']))


def controls(files):
    from csv import DictReader
    prior={}
    for path in files:
        with path.open() as f:
            for r in DictReader(f):
                if r['calendar'] not in REFERENCES:
                    continue
                if key(r) in prior:
                    raise ValueError('Duplicate saved reference')
                prior[key(r)]=r
    return prior


def run(args):
    return a.trial(args) if args[0] in REFERENCES else trial(args)


def combine(rows):
    """Keep one set of columns and types for saved and fresh ledgers."""
    normalized=[]
    for row in rows:
        r=dict(row)
        terms=r.pop('license')
        for k in METRICS:
            r.setdefault(k,'')
        r['license']=terms
        normalized.append({k:str(v) for k,v in r.items()})
    return sorted(normalized,key=key)


def check(r):
    mode=r['calendar']
    hour=int(r['scored_hours'])
    n={k:int(r[k]) for k in METRICS+('deaf','sf9_n','sf7_n','status9_us','selected')}
    turns=16*TURNS*hour
    cycle=[calendar(mode,x) for x in range(12)]
    anchors=turns*sum(v in ('anchor','base') for v in cycle)//12
    if mode.startswith('paced'):
        anchors=16*63*hour
    split='split' in cycle
    if (min(n.values())<0 or n['anchor']!=anchors or n['unmatched']!=n['deaf'] or
            n['sf9_n']!=n['sent9'] or n['sf9_n']+n['sf7_n']>turns or
            n['scheduled9']>turns-anchors or n['sent9']>n['scheduled9']+n['deaf'] or
            (n['status9_us'] and not mode.startswith('paced')) or n['muted']>n['request']):
        raise ValueError('Inconsistent booked airtime or receiver counts')
    if split or mode=='bare':
        if n['scheduled9']!=turns-anchors or n['deaf'] or n['request']:
            raise ValueError('Unexpected dynamic state on fixed appointment')
    else:
        count=63 if mode.startswith('paced') else 60
        blocked={'lost':1,'wide-loss':1,'paced-loss':4}.get(mode,0)
        if n['request']!=count*n['selected'] or n['muted']!=blocked*n['selected']:
            raise ValueError('Missing lease request')


def summarize(rows):
    keys={key(r) for r in rows}
    for r in rows:
        if r['calendar'] in MODES:
            check(r)
            if ('data24',*key(r)[1:]) not in keys:
                raise ValueError('Missing selective control')
    with patch.dict(a.PROFILES,{mode:profile(mode) for mode in MODES}):
        for result in a.summarize(rows):
            same=[r for r in rows if all(r[k]==result[k] for k in ('calendar','load','members'))]
            for name in ('anchor','scheduled9','sent9','deaf','large'):
                if result['calendar'] in MODES:
                    result[name+'_h']=round(sum(int(r[name]) for r in same)/result['hours'],3)
                else:
                    result[name+'_h']=''
            yield result


def main(argv=None):
    from argparse import ArgumentParser
    from multiprocessing import Pool
    from pathlib import Path
    cli=ArgumentParser(prog='simulate.py booked',description=__doc__,
        epilog='Reuses matching feeder references unless --refresh is set. See docs/loracell-booked/findings.md.')
    cli.add_argument('output',type=Path)
    cli.add_argument('--summary',type=Path)
    cli.add_argument('--refresh',action='store_true')
    cli.add_argument('--graphs',nargs='+',choices=('star','line','ring'),default=['ring'])
    cli.add_argument('--loads',nargs='+',choices=('eighth','half','event','plus'),default=['half'])
    cli.add_argument('--seeds',nargs='+',type=int,default=[61305])
    cli.add_argument('--members',nargs='+',type=int,choices=(24,104),default=[24,104])
    cli.add_argument('--modes',nargs='+',choices=MODES,default=['book','wide','paced'])
    cli.add_argument('--workers',type=int,default=4)
    opt=cli.parse_args(argv)
    files=[p.resolve() for p in (opt.output,opt.summary) if p]
    if not __debug__ or opt.workers<1:
        cli.error('Enable assertions and use a positive worker count')
    if len(set(files))!=len(files) or any(p.exists() or not p.parent.is_dir() for p in files):
        cli.error('Choose distinct new files in existing directories')
    jobs=[(mode,g,l,n,s) for s in opt.seeds for l in opt.loads for n in opt.members
          for g in opt.graphs for mode in (*REFERENCES,*opt.modes)]
    if len(set(jobs))!=len(jobs):
        cli.error('Select each option once')
    folder=Path(__file__).resolve().parents[1]/'docs'/'loracell-adapt'
    prior={} if opt.refresh else controls(folder/name for name in SOURCES)
    new=[job for job in jobs if job not in prior]
    print(f'Running {len(new)} trials with {len(jobs)-len(new)} matched saved controls')
    with Pool(min(len(new),opt.workers),maxtasksperchild=8) as pool:
        rows=combine([prior[j] for j in jobs if j in prior]+pool.map(run,new,chunksize=1))
    summary=list(summarize(rows))
    ex.groups.write_csv(opt.output,rows)
    if opt.summary:
        ex.groups.write_csv(opt.summary,summary)
    print('Mode         Load      Members   By 10s   DM proof   Alarm     TX s/h   Extra TX saved')
    for r in summary:
        print(f"{r['calendar']:<13}{r['load']:<9}{r['members']:>7}  "+
              ' '.join(f'{r[k]:>7.3f}%' for k in ('reach10','proof','critical'))+
              f"  {r['scored_s_h']:>8.1f}   {r['steady_saved_pct']}%")


if __name__=='__main__':
    main()
