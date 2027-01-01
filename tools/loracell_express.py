#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Regional sender access, staged transfers and feeder diversity on two passes."""
import argparse
from collections import Counter
from dataclasses import dataclass
from multiprocessing import Pool
from pathlib import Path
import random
from unittest.mock import patch

import loracell_waves as waves
from loracell_waves import groups, shared, t

GUARD=30000
ACCESS=t.tr.rf(7,72)+GUARD
FEEDER=2*ACCESS
ROBUST=t.tr.rf(9,104)+GUARD
UPLINK=ACCESS+ROBUST
PACK=groups.pack


@dataclass(frozen=True)
class Profile:
    launch:bool=False
    repeat:bool=False
    lead:int=15000
    correlation:float=0
    robust:bool=False


PROFILES={
    'dual':Profile(lead=40000),
    'stage':Profile(),
    'layout':Profile(lead=40000),
    'access':Profile(launch=True,lead=40000),
    'forward':Profile(repeat=True),
    'both':Profile(launch=True,repeat=True),
    'shared':Profile(launch=True,repeat=True,correlation=.5),
    'sf9-single':Profile(launch=True,robust=True),
    'sf9':Profile(launch=True,repeat=True,robust=True),
    'sf9-flat':Profile(launch=True,repeat=True,correlation=.5,robust=True),
    'sf9-shared':Profile(launch=True,repeat=True,correlation=.5,robust=True),
}

# Precomputed microseconds after control for the four shapes in the 18-beat
# cycle. The tuples are outer turns, busy-town turns and town batch counts.
# Both patterns have two collect/distribute pairs. No runtime schedule search.
PAIRED={
    0:((794640, 3911600, 4518464, 7500336), (1074640, 4191600, 4798464, 7276784), (2, 2, 1, 1)),
    1:((794640, 4057680, 4777616, 7646416), (1074640, 3595184, 4607616, 7342800), (2, 2, 1, 1)),
    6:((794640, 3938400, 4545264, 7527136), (1074640, 3549632, 4825264, 7332608), (1, 2, 2, 1)),
    9:((794640, 3911600, 4518464, 7343280), (1074640, 4191600, 4798464, 7165808), (2, 2, 1, 1)),
}

STAGGERED={
    0:((724640, 3194672, 4129312, 6863408), (1269216, 3487344, 4673888, 7179136), (1, 1, 2, 2)),
    1:((724640, 3340752, 4275392, 6927136), (1269216, 3627344, 4819968, 6765744), (2, 2, 1, 1)),
    6:((724640, 3876112, 4156112, 6650800), (1472448, 3553440, 4700688, 6930800), (2, 2, 1, 1)),
    9:((724640, 3194672, 4129312, 7218704), (1269216, 3474672, 4673888, 6759664), (1, 1, 2, 2)),
}


def pack(queue,now,cut,counters):
    """Preserve selective custody and priority. Requeue any trailing items in order."""
    seq=queue.custody.seq
    batch=PACK(queue,now,cut,counters)
    if batch and seq!=queue.custody.seq and hasattr(queue,'limit'):
        # A priority item is always first. The largest single object is an
        # 80-byte neighbor report. All link limits include its 24-byte envelope.
        assert queue.limit>=24+max(t.tr.COST)
        while batch.size>queue.limit:
            item=batch.items.pop()
            kind=item[1]
            batch.size-=t.tr.COST[kind]
            queue.queue[kind].appendleft(item)
            queue.n+=1
        assert batch.items and batch.size==24+sum(t.tr.COST[e[1]] for e in batch.items)
    return batch


class Router(shared.Ledger):
    def __init__(self,m):
        super().__init__(m)
        self.stage_us=m.profile.lead
        self.draw=random.Random(m.a.seed+91000)
        if m.profile.robust:
            for j,(src,_) in enumerate(self.edges):
                if src in t.HUBS:
                    self.up[j].limit=self.down[j].limit=168
                elif src>=8:
                    self.up[j].limit=104

    def parcel_reception(self,sf,batch,width):
        copies,lost=super().parcel_reception(sf,batch,width)
        profile=self.m.profile
        # The decision uses only the sender's batch. Both copies go out even
        # when the first succeeds. One custody sequence, one delivery at most.
        if (profile.repeat and sf==7 and batch and batch.size==72 and
                batch.items[0][1]==t.tr.GROUP and batch.items[0][-1].topic=='regional'):
            assert width>=2*ACCESS
            self.m.gc['paired']+=1
            second=lost if self.draw.random()<profile.correlation else self.draw.randrange(100)<self.a.loss
            return 2,lost+int(second)
        return copies,lost


def cohort(i):
    return (i//4)%2


class Trial(waves.Observe):
    def trunk(self,role,now,width):
        if role[0]=='part':
            # The existing two downlinks run on one half of the outer cells
            # while the other half sends to its hub. Keep the original indexes.
            for i in self.normal:
                if cohort(i)!=role[2]:
                    continue
                for j in range(2):
                    index=self.channels[i]
                    if index>=self.site_q[i]:
                        break
                    self.channels[i]+=1
                    if self.dl[i] or self.scheduled[i] or self.robust_dl[i]:
                        self.send_down(i,now+j*width,width,self.center(i,index))
            return
        if role[0]!='launch':
            return super().trunk(role,now,width)
        if not self.profile.launch:
            return
        sites={'SR':self.normal,'MR':t.HUBS,'town':self.hot}[role[1]]
        for i in sites:
            if len(role)>3 and cohort(i)!=role[3]:
                continue
            # Only a ready regional head may contend. A missed grant, retry
            # timer or existing primary/fallback assignment still blocks it.
            users=[u for u in sorted(self.pending[i]) if self.source[u]
                   and self.source[u][0].topic=='regional'
                   and self.source[u][0].born<=now<self.source[u][0].expires
                   and u not in self.sent and u not in self.primary and u not in self.fallback
                   and self.retry[u]<=self.tick and self.hears(u)]
            for u in users:
                self.gc['pre']+=1
                self.upload(u,now,width,collision=len(users)>1,express_sf=9 if role[1]=='MR' else 7)
                self.gc['pre_ok']+=self.decoded
                self.tried.add(u)


def validate(m,events,start,original):
    """Check each physical radio, including disjoint access during SF9 backhaul."""
    busy=Counter()
    actual=Counter()
    def endpoints(tag,role):
        name=role[1] if tag=='R' else role
        if tag=='R' and role[0]=='part':
            return [i for i in m.normal if cohort(i)==role[2]]
        if tag=='R' and role[0]=='launch' and len(role)>3:
            return [i for i in m.normal if cohort(i)==role[3]]
        if tag=='R' and (role[0]=='town' or name=='town'):
            return m.hot
        return m.normal if name=='SR' else t.HUBS

    for k,r,x,n,width in events:
        if k=='R' and r[0] in (7,9):
            radios=[]
            for edge,up,a,b,_ in r[1]:
                src,dst=m.router.edges[edge]
                radios.extend(((src,a),(dst,b)))
                pipe=(m.router.up if up else m.router.down)[edge]
                required=t.tr.rf(r[0],getattr(pipe,'limit',216))+GUARD
                assert required<=width and width-GUARD<=400000
        else:
            radios=[(i,0) for i in endpoints(k,r)]
            for i,_ in radios:
                if k=='R' and r[0]=='launch':
                    assert width==t.tr.rf(9 if i in t.HUBS else 7,72)+GUARD
                    continue
                ident=('D','SR') if k=='R' and r[0]=='part' else (k,r)
                actual[i,ident,n,width]+=1
        for i,b in radios:
            assert busy[i,b]<=x and (x>=start or b>0)
            assert x+n*width<=waves.END_US and b<m.test.radios_at(i)
            busy[i,b]=x+n*width
    expected=Counter((i,(k,r),n,width) for row in waves.access(original)
                     for k,r,_,n,width in row for i in endpoints(k,r))
    assert actual==expected


def layout(m):
    if m.wave_mode in ('dual','stage'):
        return waves.dual(m,'dual')
    baseline,old=waves.ORIGINAL(m)
    assert tuple(m.router.edges[:20])==tuple((i,t.PARENT[i]) for i in range(4,24))
    start=m.frame['start_us']
    beat=m.tick%18
    stagger=m.profile.robust
    core=t.tr.rf(9,168 if stagger else 216)+GUARD
    shape=beat if beat in (0,9) else 6 if beat%6==0 else 1
    q,v,counts=(STAGGERED if stagger else PAIRED)[shape]
    quiet=[(start+x,start+x+2*(UPLINK if stagger and j%2==0 else FEEDER)) for j,x in enumerate(q)]
    towns=[(start+x,start+x+n*FEEDER) for x,n in zip(v,counts)]
    occupied=sorted(quiet+towns)
    events=[]
    pos={}
    for row,holes,role in zip(waves.access(baseline),[occupied,quiet,towns],['MR','SR','town']):
        if role=='SR' and stagger:
            # Half the sites do their original downlink pair while the other
            # half uses the open position followed by a 104-byte uplink.
            for j in (0,2):
                event=next(e for e in row if e[0]=='D')
                row.remove(event)
                _,_,before,n,width=event
                assert n==2 and width*n<=UPLINK
                for k in (0,1):
                    when=quiet[j][0]+k*UPLINK
                    events.append(('R',('part','SR',1-k,j),when,2,width))
                    for z in range(n):
                        pos['SR',when+z*width]=old['SR',before+z*width]
                    events.append(('R',('launch','SR',j,k),when,1,ACCESS))
        elif role!='MR' and not (stagger and beat in (6,12)):
            holes=[(x-(ACCESS if j%2==0 else 0),y) for j,(x,y) in enumerate(holes)]
            for j in (0,2):
                events.append(('R',('launch',role,0),holes[j][0],1,ACCESS))
        selected=list(waves.place(row,holes,start,old,pos))
        events.extend(selected)
        if role=='MR':
            # Use the latest whole opening before the spine, if one exists.
            for j in (0,2):
                width=t.tr.rf(9,72)+GUARD
                target=max(quiet[j][1],towns[j][1])
                at=target-width
                for a,b in sorted(holes+[(x,x+n*w) for k,r,x,n,w in selected],reverse=True):
                    if a<at+width and at<b:
                        at=a-width
                if start<=at and target-at<1500000:
                    events.append(('R',('launch','MR',0),at,1,width))
    assert len(pos)==len(old)+4*stagger

    def turn(at,sf,width,entries):
        events.append(('R',(sf,tuple(entries)),at,1,width))

    for j in range(4):
        up=j%2==0
        for k in range(2):
            links=(((1+k+2*b)*4+h,up,0,b,100+4*j+2*k+b) for b in range(2) for h in t.HUBS)
            if stagger and up:
                turn(quiet[j][0]+k*UPLINK+ACCESS,9,ROBUST,links)
            else:
                turn(quiet[j][0]+k*FEEDER,7,FEEDER,links)
        for k in range(counts[j]):
            turn(towns[j][0]+k*FEEDER,7,FEEDER,((h,up,0,0,120+2*j+k) for h in t.HUBS))

    def sweep(at,phase,base):
        for k,row in enumerate(waves.order(m.test.graph,phase)):
            turn(at+k*core,9,core,((m.router.edges.index((x,y)),up,1,1,base+k) for x,y,up in row))
    for j in (0,2):
        left=max(quiet[j][1],towns[j][1])
        right=min(quiet[j+1][0],towns[j+1][0])
        assert right-left>=6*core+50000
        sweep(left+25000,j//2,140+j*3)
    assert 110000+6*core<=quiet[0][0]
    sweep(110000,1,160)
    events.sort(key=lambda e:e[2])
    validate(m,events,start,baseline)
    return events,pos


def score(m):
    row=waves.measure(m)
    row.update({key:m.gc[key] for key in ('paired','pre','pre_ok')})
    return row


ERASURE=t.erasure


def flat_loss(case,x,y,sf,tick):
    """Sensitivity only. No SF9 advantage for the sixteen outer feeder uplinks."""
    return ERASURE(case,x,y,7 if x>=8 and sf==9 else sf,tick)


def trial(args):
    mode,graph,load,members,seed=args
    loss=flat_loss if mode=='sf9-flat' else t.erasure
    with patch.object(t,'erasure',loss),patch.object(groups,'Small',Trial),patch.object(Trial,'wave_mode',mode,create=True), \
         patch.object(Trial,'profile',PROFILES[mode],create=True),patch.object(shared,'Ledger',Router), \
         patch.object(shared,'layout',layout),patch.object(groups,'measure',score),patch.object(groups,'pack',pack):
        result=groups.trial(('range4',graph,load,members,'spare',seed,'spread'))
    return dict(calendar=mode,**result)


def summarize(rows):
    def key(r):
        return tuple(r[k] for k in ('load','graph','members','seed'))
    controls={key(r):r for r in rows if r['calendar']=='dual'}
    for r in rows:
        if key(r) not in controls or int(r['path_wanted'])!=int(controls[key(r)]['path_wanted']):
            raise ValueError('Missing dual control or unmatched path')
        if not 0<=int(r['pre_ok'])<=int(r['pre']) or int(r['paired'])<0:
            raise ValueError('Invalid launch or copy counts')
    for result in waves.summarize(rows):
        same=[r for r in rows if all(r[k]==result[k] for k in ('calendar','load','members'))]
        def total(k):
            return sum(int(r[k]) for r in same)
        result['path10']=round(100*total('path10')/total('path_wanted'),4) if total('path_wanted') else ''
        result['passed50']=sum(2*int(r['hear10'])>int(r['regional_wanted']) for r in same)
        result['passed99']=sum(100*int(r['all_verified'])>=99*int(r['all_planned']) for r in same)
        result['copy_s_h']=round(total('paired')*t.tr.rf(7,72)/(waves.S*total('run_hours')),4)
        yield result


def main(argv=None):
    cli=argparse.ArgumentParser(prog='simulate.py express',description=__doc__,
        epilog='Always includes the adopted two-pass control. See docs/loracell-express/findings.md.')
    cli.add_argument('output',type=Path)
    cli.add_argument('--summary',type=Path)
    cli.add_argument('--modes',nargs='+',choices=tuple(PROFILES),default=['both','shared','sf9-shared'])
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
    modes=a.modes if 'dual' in a.modes else ['dual',*a.modes]
    jobs=[(mode,g,l,n,s) for s in a.seeds for l in a.loads for g in a.graphs for n in a.members for mode in modes]
    if len(set(jobs))!=len(jobs):
        cli.error('Select each option once')
    with Pool(min(a.workers,len(jobs)),maxtasksperchild=8) as pool:
        rows=pool.map(trial,jobs,chunksize=1)
    summary=list(summarize(rows))
    groups.write_csv(a.output,rows)
    if a.summary:
        groups.write_csv(a.summary,summary)
    print('Calendar    Load    Members     By 10s   By 60s   DM proof  Critical 180s   >50% runs')
    for r in summary:
        print(f"{r['calendar']:<12}{r['load']:<8}{r['members']:>7}   " +
              ' '.join(f'{r[k]:>8.3f}%' for k in ('reach10','reach60','proof','critical')) +
              f"    {r['passed50']}/{r['runs']}")


if __name__=='__main__':
    main()
