#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived simulation data CC BY 4.0.
"""Lightweight single-channel comparators for the LoraCell tier fixture.

One discrete event per frame start/end, not a firmware emulator. Only simulate
links of interest, plus their interfering transmissions. No TDMA engine runs.
"""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from heapq import heappop, heappush
import math
import random

import loracell_tiers as t
from loracell_tiers import START, END, B, H, S, b

# SF, bandwidth in Hz, assumed preamble. Explicit header, CRC, 4/5.
PHY={'us':(7,62500,8),'longfast':(11,250000,16),'mediumfast':(9,250000,16)}
CLIENT=24
STOP=END+H


@dataclass(frozen=True)
class Profile:
    mode:str
    load:str
    graph:str='ring'
    # A direct peer in the same catchment is a favorable layout assumption.
    peers:bool=True
    # Disable hidden terminals for a best-case scheduling sensitivity.
    ideal:bool=False
    # MeshCore retries here are application policy, independent of the radio.
    attempts:int=3

    def __post_init__(self):
        if self.mode not in PHY or not 1<=self.attempts<=5:
            raise ValueError('unknown preset or invalid application retry budget')
        self.case()

    def case(self):
        return t.Case(self.graph,'split',self.load)


@lru_cache(None)
def air(mode,size):
    sf,bw,pre=PHY[mode]
    symbol=(1<<sf)*S//bw
    assert 0<size<=255 and symbol<16000
    blocks=math.ceil((8*size+44-4*sf)/(4*sf))
    return (4*(pre+8+5*max(blocks,0))+17)*symbol//4


def size(mode,kind,hops):
    # 16 application bytes. MeshCore uses two-byte relay hashes. Direct
    # paths shrink per hop, flood paths grow. Meshtastic protobuf estimates.
    if mode=='us':
        return (6 if kind=='ack' else 37 if kind=='group' else 38)+2*hops
    return 16+({'ack':9+12,'group':4+16,'data':4+16+12,'sensor':4+16+12}[kind])


@lru_cache(None)
def route(a,i,j):
    path=[i]
    while i!=j:
        i=t.next_hop(a,False)[i,j]
        path.append(i)
    return tuple(path)


def samples(m):
    # Identical time of generation to the periodic QK rows, before CSMA jitter.
    for tick in range(m.first,m.stop):
        row=b.ROWS.get(tick%18)
        if row is None:
            continue
        for i,users in enumerate(m.users):
            width=b.PRIMARY[m.cells[i]['role']]
            for u in users[row*width:(row+1)*width]:
                if u in m.enrolled:
                    yield u,tick*B


@dataclass(eq=False)
class Packet:
    kind:str
    post:object
    path:tuple
    expiry:int
    index:int=0
    tries:int=1
    # For a flood, share one set of repeaters per packet, not per destination.
    seen:object=None
    goal:object=None
    deferrals:int=0


class Mesh:
    def __init__(self,a,seed):
        self.a=a
        self.case=a.case()
        with t.model(self.case):
            self.m=m=t.build(self.case,seed)
        self.rng=random.Random(seed+88273)
        self.us=a.mode=='us'
        sf,bw,pre=PHY[a.mode]
        # Extrapolate the existing synthetic sensitivity curve at common
        # power. Retain its packet errors and correlated shadow distribution.
        self.threshold=-110-3*(sf-5)+10*math.log10(bw/500000)
        self.near=[[i] for i in range(CLIENT)]
        self.links={}
        for x,y in t.links(self.case):
            self.near[x].append(y)
            self.near[y].append(x)
            self.links[x,y]=self.links[y,x]=(x,y)
        self.events=[]
        self.seq=0
        self.c=Counter(clients=len(m.enrolled))
        self.busy=[0]*CLIENT
        self.local=[0]*CLIENT
        self.rx=[None]*CLIENT
        self.done={}
        self.ack={}
        self.birth={}
        self.landed=set()
        self.stations=Counter()
        self.traffic=Counter()
        self.period=air(a.mode,size(a.mode,'data',2))
        self.hops=max(len(route(self.case,i,j)) for i in t.PARENT for j in t.PARENT)
        assert self.hops<=7
        self.now=m.first*B
        for g in m.groups:
            self.at(g[0].born,self.submit,g[0])
        for p in sorted(m.urgent_posts|m.alarms,key=lambda p:(p.born,p.sender)):
            self.at(p.born,self.submit,p)
        for p in m.group_offer:
            self.at(p.born,self.group,p)
        for u,at in samples(m):
            self.at(at+self.rng.randrange(B),self.reading,(u,at))
            self.c['samples']+=START<=at<END
        assert self.c['samples']==40*len(m.enrolled)

    def at(self,when,fn,*args):
        assert when>=self.now
        if when<STOP:
            self.seq+=1
            heappush(self.events,(when,self.seq,fn,args))

    def run(self):
        while self.events:
            self.now,_,fn,args=heappop(self.events)
            fn(*args)
        self.c['peak_relay_us']=max(self.stations.values(),default=0)
        assert self.c['peak_relay_us']<=4*H
        assert self.c['tx_us']==sum(self.traffic.values())
        return self.score()

    def site(self,node):
        return node if node<CLIENT else self.m.home[node-CLIENT]

    def submit(self,p):
        u=p.sender
        i=self.m.home[u]
        self.birth[p]=self.now
        if p in self.m.alarms:
            for offset in (0,30,90):
                self.at(self.now+offset*S,self.reading,p)
            return
        v=next(iter(p.targets.values()))[0]
        j=self.m.home[v]
        via=() if i==j and self.direct(u,v) else route(self.case,i,j)
        self.queue(Packet('data',p,(u+CLIENT,*via,v+CLIENT),self.now+H))

    def direct(self,u,v):
        return self.a.peers

    def frame_airtime(self,x,hops):
        return air(self.a.mode,size(self.a.mode,x.kind,hops))

    def on_air(self,src,span,until,lost):
        """Optional receiver accounting for studies with peer visibility."""

    def defer_until(self,x,free):
        window=self.period<<min(x.deferrals,5)
        return free+self.rng.randrange(10000,window+10000)

    def reading(self,p):
        u,at=p if isinstance(p,tuple) else (p.sender,p.born)
        i=self.m.home[u]
        path=(u+CLIENT,*route(self.case,i,t.PARENT[i]))
        self.queue(Packet('sensor',p,path,at+180*S))

    def group(self,p):
        src=0 if p.sender<0 else p.sender+CLIENT
        self.queue(Packet('group',p,(src,),p.expires,seen={src}))

    def queue(self,x,delay=0):
        # Short randomized contention, with additional backoff after busy CAD.
        wait=self.rng.randrange(10000,max(30000,self.period//2))
        self.at(self.now+delay+wait,self.start,x)

    def footprint(self,src,i):
        return self.near[i] if src<CLIENT else (i,)

    def sensed(self,src,i,span):
        return max(self.busy[j] for j in span) if self.a.ideal else (
            self.busy[i] if src<CLIENT else self.local[i])

    def attempt_limit(self,x):
        return 5 if x.kind=='data' and not x.index else 3

    def start(self,x):
        now=self.now
        src=x.path[x.index]
        i=self.site(src)
        if now>=x.expiry or (x.kind=='data' and not x.index and x.post in self.ack):
            return
        if not self.us and x.seen is None and x.tries==self.attempt_limit(x):
            # Last attempt uses flooding for the remaining hop budget.
            x.goal=x.path[-1]
            x.path=x.path[:x.index+1]
            x.seen=set(x.path)
            self.c['fallback']+=1
        span=self.footprint(src,i)
        free=self.sensed(src,i,span)
        if now<free:
            self.c['defer']+=1
            # Bound repeated CAD work under saturation. This approximates a
            # widening contention window, not either firmware's exact timer.
            retry=self.defer_until(x,free)
            x.deferrals+=1
            self.at(retry,self.start,x)
            return
        # A relay can only hear one frame. An adjacent site's clients can
        # be hidden from this transmitter. Mark both overlapping decodes lost.
        hops=x.index if x.seen is not None else max(0,len(x.path)-x.index-2)
        until=now+self.frame_airtime(x,hops)
        if until>min(STOP,x.expiry):
            return
        if x.seen is None and x.index+1<len(x.path):
            dst=x.path[x.index+1]
            assert self.site(dst) in span or (dst>=CLIENT and i in self.footprint(dst,self.site(dst)))
        lost=set()
        for j in span:
            if self.busy[j]>now:
                self.rx[j].add(j)
                lost.add(j)
            if until>=self.busy[j]:
                self.rx[j]=lost
                self.busy[j]=until
        self.local[i]=until
        self.on_air(src,span,until,lost)
        self.traffic[x.kind]+=until-now
        if src<CLIENT:
            self.stations[src]+=until-now
            self.c['relay_tx']+=1
        self.c['tx_us']+=until-now
        self.c['tx_frames']+=1
        self.c[x.kind+'_tx']+=1
        self.at(until,self.finish,x,lost)

    def client(self,u,up):
        m=self.m
        radio=m.radio
        tick=self.now//B
        old=radio.last[u]
        if tick!=old:
            # Sample the same slow-fade process directly across silent gaps.
            dt=tick-(m.first if old<0 else old)
            z=radio.decay**dt
            radio.shadow[u]=z*radio.shadow[u]+math.sqrt(1-z*z)*self.rng.gauss(0,4)
            radio.last[u]=tick
        power=radio.power[u]+radio.shadow[u]+self.rng.gauss(0,4)-3*up
        if self.rng.randrange(32)==0:
            power-=12
        return power>=self.threshold and self.rng.random()>=(m.a.access_loss if up else m.a.dl_loss)

    def hear(self,src,dst,lost):
        if dst<CLIENT and dst in lost:
            self.c['collisions']+=1
            return False
        if src<CLIENT and dst<CLIENT:
            x,y=self.links[src,dst]
            # Use the favorable feeder-loss class for either narrow preset.
            return self.rng.randrange(100)>=t.erasure(self.case,x,y,9,self.now//B)
        if src>=CLIENT and dst>=CLIENT:
            # No pairwise geometry. One peer RF decode with the weaker margin.
            v=min((src-CLIENT,dst-CLIENT),key=self.m.radio.power.__getitem__)
            return self.client(v,True)
        return self.client(src-CLIENT,True) if src>=CLIENT else self.client(dst-CLIENT,False)

    def finish(self,x,lost):
        if x.seen is not None:
            return self.flood(x,lost)
        src,dst=x.path[x.index:x.index+2]
        p=x.post
        ok=self.hear(src,dst,lost)
        if not x.index and x.kind=='data':
            # MeshCore app waits for a real receipt. A Meshtastic source
            # can stop on the first implicit relay confirmation. Successful
            # next-hop decode is a proxy for that confirmation.
            limit=self.a.attempts if self.us else 5
            if x.tries<limit and (self.us or dst>=CLIENT or not ok):
                delay=max(4*S,2*len(x.path)*(self.period+200000))
                self.queue(Packet(x.kind,p,x.path,x.expiry,0,x.tries+1),delay)
        if not ok:
            # Approximate learned next-hop relaying, including a final
            # managed flood on a failed learned route. Endpoint ACKs are
            # never inferred from the success of this hop.
            if not self.us and dst<CLIENT and x.index+2<len(x.path):
                origin=x.kind=='data' and x.index==0
                if not origin and x.tries<3:
                    self.queue(Packet(x.kind,p,x.path,x.expiry,x.index,x.tries+1),2*self.period+300000)
            return
        if x.index+2<len(x.path):
            self.queue(Packet(x.kind,p,x.path,x.expiry,x.index+1),30000)
        else:
            self.arrived(x)

    def arrived(self,x):
        p=x.post
        now=self.now
        if x.kind=='sensor':
            if p not in self.landed:
                self.landed.add(p)
                if isinstance(p,tuple) and START<=p[1]<END:
                    self.c['landed']+=1
                    self.c['fresh']+=now-p[1]<180*S
            return
        if x.kind=='ack':
            assert p in self.done and now>self.done[p]
            self.ack.setdefault(p,now)
            return
        if p not in self.done:
            self.done[p]=now
            if p in self.m.replies:
                q,pause=self.m.replies[p]
                self.at(now+pause,self.submit,q)
        self.queue(Packet('ack',p,x.path[::-1],x.expiry),200000 if self.us else 30000)

    def flood(self,x,lost):
        p=x.post
        src=x.path[-1]
        i=self.site(src)
        if x.goal is not None:
            if (x.goal>=CLIENT and self.site(x.goal)==i and
                    (src<CLIENT or self.a.peers) and self.hear(src,x.goal,lost)):
                self.arrived(Packet(x.kind,p,x.path+(x.goal,),x.expiry))
                return
        elif src<CLIENT or self.a.peers:
            for u in p.targets.get(i,()):
                if u==p.sender or u in p.heard:
                    continue
                if self.hear(src,u+CLIENT,lost):
                    p.heard.add(u)
                    if START<=p.born<END and p.topic=='regional':
                        for k in (10,30,60):
                            self.c['regional'+str(k)]+=self.now-p.born<=k*S
                        self.c['regional_same']+=self.now//B==p.born//B
        for j in self.near[i][1:] if src<CLIENT else (i,):
            if j not in x.seen and self.hear(src,j,lost):
                x.seen.add(j)
                if j==x.goal:
                    self.arrived(Packet(x.kind,p,x.path+(j,),x.expiry))
                elif x.index<self.hops:
                    self.queue(Packet(x.kind,p,x.path+(j,),x.expiry,x.index+1,
                                      seen=x.seen,goal=x.goal),30000)

    def score(self):
        m,c=self.m,self.c
        for p in m.group_offer:
            if START<=p.born<END:
                n=sum(len(us)-(p.sender in us) for us in p.targets.values())
                for key in ('group',p.topic):
                    c[key+'_wanted']+=n
                    c[key+'_heard']+=len(p.heard)
        for p in m.alarms:
            if START<=p.born<END:
                c['alarm_n']+=1
                c['alarm_done']+=p in self.landed
        for p in m.urgent_posts:
            if START<=p.born<END:
                c['urgent_n']+=1
                c['urgent_verified']+=p in self.ack
        return c
