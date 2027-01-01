#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Generated data CC BY 4.0.
"""LoRa backhaul with local Wi-Fi only. Score traffic between tower routers."""
import argparse
from collections import Counter,deque
from dataclasses import dataclass,replace
from functools import lru_cache
from heapq import heappop,heappush
import json
from pathlib import Path
import random

import qk_chat_channel as chat
from qk_control import Custody
import qk_simplify as packed
from qk_mobility import b,sb,SEEDS

SEC=b.SECOND
H=3600*SEC
BEAT=10*SEC
DATA,RECEIPT,GROUP,SENSOR=range(4)
LOCAL_BATCH=4
COLLECTORS=('core','edge','summary','mirror','outage','fallback')
# Co-located nodes within 1 m. Assumed time including an application reply
# (microseconds), then probability of an unsuccessful exchange. No WAN.
WIFI_US=3000
WIFI_LOSS=.001
COST=(48,48,48,24)
NAMES=('post','receipt','group','sample')
rf=lru_cache(maxsize=None)(b.q.rf)
TURNS=[[(t,r.endswith('>'),r.strip('<>'),w) for k,r,t,n,w in events if k=='R']
       for events,_ in packed.shapes()]


def population(work,i):
    if work.startswith('seats'):
        return int(work[5:])
    return dict(messages=0,mixed=(96,48,24)[i%3],venue=96,quiet=24,storm=48)[work]


def boards(a):
    """Include tower radios for cell access and backhaul, excluding user devices."""
    n=a.spokes
    if a.route in ('peer','pool'):
        return n*a.radios
    hubs=3 if a.route in ('district','local','cluster','hybrid') else 1
    dual=a.route in ('dedicated','district','local') and a.radios>1
    return n*(1+int(dual))+hubs*a.radios


@dataclass(frozen=True)
class Config:
    spokes:int=8
    radios:int=1
    lend:bool=True
    rate:int=600
    work:str='messages'
    hours:int=4
    ack:int=100
    loss:int=5
    route:str='shared'
    collector:str='core'

    @property
    def banks(self):
        return min(self.spokes,max(1,self.radios-int(not self.lend)))


class Pipe:
    def __init__(self):
        self.queue=[deque() for _ in NAMES]
        self.n=0
        self.custody=Custody()
        self.reports=0
        self.last=-100*H
        self.peak=0

    def put(self,item,c):
        typ=item[1]
        if self.n>=(248 if typ==SENSOR else 256):
            c[NAMES[typ]+'_drop']+=1
            return
        self.queue[typ].append(item)
        self.n+=1
        self.peak=max(self.peak,self.n)

    def next_packet(self,now,cut,c):
        link=self.custody
        retry=link.due(cut)
        if retry:
            return retry
        if link.pending and link.seq-min(link.pending)>=8:
            return None
        # 24 B protected trunk envelope plus a 20 B IPv4 and 8 B UDP header.
        size,items=52,[]
        while True:
            options=[]
            for typ,q in enumerate(self.queue):
                while q and q[0][2]<=now:
                    c[NAMES[typ]+'_expired']+=1
                    q.popleft()
                    self.n-=1
                if q and q[0][0]<=cut and size+COST[typ]<=216:
                    options.append((typ==SENSOR,q[0][0],typ))
            if not options:
                break
            k=min(options)[2]
            items.append(self.queue[k].popleft())
            size+=COST[k]
            self.n-=1
        return link.insert(items,size,now) if items else None


class Star:
    stage_us=40000

    def parcel_reception(self,sf,batch,width):
        """Return physical transmissions and erasures for one custody parcel."""
        return 1,int(self.noise.randrange(100)<self.a.loss)

    def __init__(self,a,seed):
        assert 1<=a.banks<=(5 if a.route=='hybrid' else 4) and a.spokes>=2 and a.hours>=3
        self.a=a
        self.end=a.hours*H
        self.c=Counter()
        self.arrivals=[]
        self.count=0
        self.up=[Pipe() for _ in range(a.spokes)]
        self.down=[Pipe() for _ in range(a.spokes)]
        self.bus_free=Counter()
        self.edge_rng=random.Random(seed+789612)
        self.last_summary={}
        self.bus_rng=random.Random(seed+122)
        self.noise=random.Random(seed+651)
        self.air=deque()
        self.charge=0
        self.peak=0
        self.plan(seed)
        self.cursor=0

    def schedule(self,t,kind,src,dst,expires,state):
        if t>=self.end:
            return
        self.count+=1
        heappush(self.arrivals,(t,self.count,src,(t,kind,expires,dst,state)))

    def post(self,t,src,dst,gaps,scored,limit,ack):
        state=(src,gaps,scored,t,limit,ack)
        self.schedule(t,DATA,src,dst,limit,state)

    def plan(self,seed):
        a=self.a
        traffic=random.Random(seed+7915)
        dest=random.Random(seed+723)
        for _ in range(round(a.hours*a.rate/6)):
            # Preserve the reference workload's timing and thinking delays.
            traffic.sample(range(96),2)
            src,dst=dest.sample(range(a.spokes),2)
            t=traffic.randrange(self.end)
            gaps=tuple(traffic.choice(chat.GAPS)*SEC for _ in range(5))
            scored=H<=t<self.end-H
            self.c['dialogs']+=scored
            self.post(t,src,dst,gaps,scored,t+H,dest.randrange(100)<a.ack)
        if a.work=='messages':
            return
        g=random.Random(seed+71698)
        # Site publications are already at the local router. Each copy
        # delivered to another tower counts once, independent of subscribers.
        for _ in range(a.hours*60):
            t=g.randrange(self.end)
            self.schedule(t,GROUP,g.randrange(a.spokes),-1,t+180*SEC,(H<=t<self.end-H,t))
        for i in range(a.spokes):
            seats=population(a.work,i)
            period=180*SEC
            batches={}
            def reading(t):
                scored=H<=t<self.end-H
                # Only busy collectors get a short-range IP feed. Keep normal
                # RF forwarding elsewhere and during quiet storm periods.
                direct=a.collector!='core' and (seats>=80 or a.work=='storm' and t%H<600*SEC)
                if direct:
                    batches.setdefault((t//BEAT+1)*BEAT,[]).append((t,scored))
                if not direct or a.collector=='mirror':
                    self.schedule(t,SENSOR,i,-1,t+period,(scored,t))
            for _ in range(seats):
                for t in range(g.randrange(period),self.end,period):
                    reading(t)
                    if a.work=='storm' and t%H<600*SEC:
                        for j in range(1,4):
                            reading(t+j*SEC)
            for t,batch in sorted(batches.items()):
                ordered=sorted(batch)
                for k in range(0,len(ordered),6):
                    self.schedule(t,LOCAL_BATCH,i,-1,t+250000,ordered[k:k+6])

    def collect_local(self,src,item):
        t,_,deadline,_,readings=item
        n=sum(int(scored) for _,scored in readings)
        self.c['local_wanted']+=n
        assert 1<=len(readings)<=6 and 52+24*len(readings)<=216
        before=self.c['bus_us']
        mode=self.a.collector
        dark=mode in ('outage','fallback') and 1200*SEC<=t%H<2100*SEC
        received=self.local(t,deadline,1,src,True,dark)
        self.c['local_us']+=self.c['bus_us']-before
        self.c['local_batches']+=1
        self.c['local_failed']+=received is None
        if received is not None:
            self.c['local_done']+=n
        # Suppress retry storms during a collector outage. A fallback
        # experiment separately prices individual records on the RF route.
        def inject(start,born,scored):
            self.c['samples']+=scored
            message=(start,SENSOR,born+180*SEC,-1,(scored,born))
            if self.a.route=='shared':
                self.up[src].put(message,self.c)
            else:
                dest=self.edges[src][1] if self.a.route in ('local','cluster','hybrid') else self.sink
                self.forward(src,(start,SENSOR,message[2],dest,message[4]),start)
        if received is None and mode=='fallback':
            for born,scored in readings:
                inject(deadline,born,scored)
        if received is not None and mode=='summary' and self.last_summary.get(src)!=t//(60*SEC):
            self.last_summary[src]=t//(60*SEC)
            inject(received,t,H<=t<self.end-H)

    def arrive(self,t):
        while self.arrivals and self.arrivals[0][0]<=t:
            _,_,src,item=heappop(self.arrivals)
            _,kind,_,_,state=item
            if kind==LOCAL_BATCH:
                self.collect_local(src,item)
                continue
            if kind==SENSOR:
                self.c['samples']+=state[0]
            elif kind==GROUP:
                self.c['groups']+=state[0]*(self.a.spokes-1)
            self.up[src].put(item,self.c)

    def local(self,t,cutoff,radio,site=-1,collector=False,dark=False):
        # One controller per site. No routing between stations.
        if radio==0:
            return t
        self.c['bus_requests']+=1
        for attempt in range(3):
            end=max(t,self.bus_free[site])+WIFI_US
            if end>cutoff:
                self.c['bus_deadline']+=1
                break
            self.bus_free[site]=end
            self.c['bus_tries']+=1
            self.c['bus_retries']+=attempt>0
            self.c['bus_us']+=WIFI_US
            if not dark and (self.edge_rng if collector else self.bus_rng).random()>=WIFI_LOSS:
                return end
        self.c['bus_missed']+=1
        return None

    def deliver(self,item,up,i,t):
        _,kind,expiry,dst,state=item
        c=self.c
        if t>=expiry or t>=self.end:
            c[NAMES[kind]+'_expired']+=1
            return
        if kind==SENSOR:
            assert up
            c['collected']+=state[0]
        elif up:
            for j in (range(self.a.spokes) if kind==GROUP else (dst,)):
                if j!=i:
                    self.down[j].put((t,kind,expiry,j,state),c)
        elif kind==GROUP:
            c['groups_done']+=state[0]
        elif kind==RECEIPT:
            scored,born=state
            c['acked']+=scored
            c['ack60']+=scored and t-born<=60*SEC
        else:
            src,gaps,scored,born,limit,ack=state
            c['served']+=H<=t<self.end-H
            if scored:
                c['done']+=1
                c['ten']+=t-born<=10*SEC
                c['minute']+=t-born<=60*SEC
                c['complete']+=not gaps
                c['needed']+=ack
            if ack:
                self.schedule(t,RECEIPT,dst,src,limit,(scored,born))
            if gaps and t+gaps[0]<limit:
                self.post(t+gaps[0],dst,src,gaps[1:],scored,limit,ack)

    def send(self,i,radio,up,t,width,sf,ends=None):
        c=self.c
        pipe,rev=(self.up[i],self.down[i]) if up else (self.down[i],self.up[i])
        (src,tx),(dest,rx)=ends or (((i,0),(-1,radio)) if up else ((-1,radio),(i,0)))
        cut=t-self.stage_us if tx else t
        batch=pipe.next_packet(t,cut,c)
        reports=rev.custody.report(cut)
        if rev.custody.dirty and reports:
            pipe.reports=4
            rev.custody.dirty=False
        if not batch and not pipe.reports and t-pipe.last<60*SEC:
            return
        if tx and self.local(cut,t,tx,src) is None:
            if batch:
                batch.sent=t-2*BEAT
            return
        if batch:
            c['retry']+=batch.sent!=t
            batch.sent=t
        pipe.last=t
        if pipe.reports:
            pipe.reports-=1
        us=rf(sf,batch.size if batch else 52)
        assert us+30000<=width and us<=400000
        copies,lost=self.parcel_reception(sf,batch,width)
        assert 0<=lost<=copies and copies>=1 and copies*(us+30000)<=width
        us*=copies
        c['up_us' if up else 'hub_us']+=us
        c['rf_tx']+=copies
        if not up:
            self.air.append((t,us))
            self.charge+=us
            while self.air[0][0]<=t-H-BEAT:
                self.charge-=self.air.popleft()[1]
            self.peak=max(self.peak,self.charge)
        c['erased']+=lost
        if lost==copies:
            return
        # Deliver simultaneous receptions to the local bus in one batch
        # at the end of the scheduled RF interval, independent of lane order.
        ready=t+width-30000
        if rx:
            ready=self.local(ready,ready+100000,rx,dest)
            if ready is None:
                return
        rev.custody.confirm(reports)
        if batch and pipe.custody.hear(batch,ready):
            for item in batch.items:
                self.deliver(item,up,i,ready)

    def run(self):
        a=self.a
        for beat in range(a.hours*360):
            for at,up,role,width in TURNS[beat%18]:
                if role!='LR':
                    continue
                t=beat*BEAT+at
                self.arrive(t)
                for lane in range(a.banks):
                    i=(self.cursor+lane)%a.spokes
                    radio=lane+int(a.radios>1 and not a.lend)
                    self.send(i,radio,up,t,width,9)
                if not up:
                    self.cursor=(self.cursor+a.banks)%a.spokes
        self.c['peak_us']=self.peak
        self.c['queue_peak']=max(p.peak for p in self.up+self.down)
        assert self.c['acked']<=self.c['done']<=self.c['dialogs']*6
        return self.c


def complete_graph(start,n):
    return [(start+i,start+j) for i in range(n) for j in range(i+1,n)]


def topology(a):
    n=a.spokes
    if a.route in ('peer','pool'):
        return complete_graph(0,n),0
    if a.route in ('district','local','cluster','hybrid'):
        assert n%3==0 and a.radios<=dict(cluster=4,hybrid=5).get(a.route,3)
        return [(i,n+(i+i//3)%3) for i in range(n)]+complete_graph(n,3),n
    return [(i,n) for i in range(n)],n


def calendar(a,beat):
    """Emit nonoverlapping groups of simultaneous, same-direction turns.

    Each entry identifies an edge, direction, and the interface at each end.
    Interface zero is the client's radio on a shared controller.
    """
    n,k=a.spokes,a.banks
    turns=TURNS[beat%18]
    if a.route=='shared':
        count=beat*2
        for t,up,r,w in turns:
            if r=='LR':
                yield t,w,9,[((count*k+j)%n,up,0,j+int(a.radios>1 and not a.lend)) for j in range(k)]
                count+=int(not up)
    elif a.route=='tiered':
        assert n%2==0 and k<=2
        pos={'LR':beat*2,'SR':beat*2}
        for t,up,r,w in turns:
            lanes=min(k,n//2)
            yield t,w,9 if r=='LR' else 7,[(2*((pos[r]*lanes+j)%(n//2))+int(r=='LR'),up,0,j)
                                              for j in range(lanes)]
            pos[r]+=int(not up)
    elif a.route in ('dedicated','peer','pool'):
        isolated=a.radios>1
        if a.route=='dedicated':
            assert isolated and not a.lend and k in (1,2,4)
        links=n*(n-1)//2 if a.route=='peer' else n
        if a.route in ('peer','pool'):
            k=1
        cycles=8//k if isolated else 2
        if isolated:
            turns=[(600000+j*(8800000//cycles)+d*460000,not d,'LR',rf(9,216)+30000)
                   for j in range(cycles) for d in range(2)]
        count=beat*cycles
        for t,up,r,w in turns:
            if r=='LR':
                if a.route=='pool':
                    # Each tower has a turn on a common receive channel.
                    # Only the transmitter knows which local queue to use.
                    yield t,w,9,[((count*2+int(not up))%n,True,int(isolated),int(isolated))]
                    count+=int(not up)
                    continue
                yield t,w,9,[((count*k+j)%links,up,int(isolated),j+int(isolated)) for j in range(k)]
                count+=int(not up)
    elif a.route=='hybrid':
        # One isolated regional interface per hub. The other radios share
        # ordinary SR-facing appointments with single-radio edge sites.
        short=replace(a,route='cluster',radios=a.radios-1)
        service=[row for row in calendar(short,beat) if row[2]==7]
        for j,at in enumerate((650000,1600000,3300000,6250000,8010000,8880000)):
            for d in range(2):
                service.append((at+450000*d,rf(9,216)+30000,9,
                                [(n+j%3,not d,a.radios-1,a.radios-1)]))
        yield from sorted(service)
    elif a.route in ('district','local','cluster'):
        # A complete long-range triangle links three short-range stars.
        # Each cluster reuses the SR spectrum in a different coverage area.
        isolated=a.radios>1 and a.route!='cluster'
        lanes=min(n//3,max(1,a.radios-int(isolated)))
        cycles=6 if isolated else 2
        if isolated:
            turns=[(550000+j*1500000+t,up,r,rf(sf,216)+30000) for j in range(cycles)
                   for t,up,r,sf in ((0,True,'SR',7),(225000,False,'SR',7),
                                     (490000,True,'LR',9),(980000,False,'LR',9))]
        count={'SR':beat*cycles,'LR':beat*cycles}
        for t,up,r,w in turns:
            if r=='LR':
                yield t,w,9,[(n+count[r]%3,up,int(isolated),int(isolated))]
            else:
                yield t,w,7,[(3*((count[r]*lanes+j)%(n//3))+s,up,int(isolated),int(isolated)+j)
                             for j in range(lanes) for s in range(3)]
            count[r]+=int(not up)
    else:
        raise ValueError(a.route)


class Fabric(Star):
    def __init__(self,a,seed):
        super().__init__(a,seed)
        self.edges,self.sink=topology(a)
        self.up=[Pipe() for _ in self.edges]
        self.down=[Pipe() for _ in self.edges]
        self.route={}
        self.nodes=set()
        adj={}
        for e,(i,j) in enumerate(self.edges):
            adj.setdefault(i,[]).append((j,self.up[e]))
            adj.setdefault(j,[]).append((i,self.down[e]))
        for node in adj:
            seen={node}
            pending=deque([(node,None)])
            while pending:
                i,via=pending.popleft()
                for j,p in adj[i]:
                    if j in seen:
                        continue
                    seen.add(j)
                    self.route[node,j]=via or p
                    pending.append((j,via or p))
            assert seen==set(adj)
        self.cuts={i:deque() for i in adj}
        self.tx_sum=Counter()
        self.outgoing=[[] for _ in adj]
        for e,(i,j) in enumerate(self.edges):
            self.outgoing[i].append((e,True,self.up[e],self.down[e]))
            self.outgoing[j].append((e,False,self.down[e],self.up[e]))
        self.hub_peak=0

    def forward(self,site,item,t):
        _,kind,expiry,dest,state=item
        if t>=expiry or t>=self.end:
            self.c[NAMES[kind]+'_expired']+=1
            return
        if kind==GROUP:
            by={}
            for j in dest:
                if j==site:
                    self.c['groups_done']+=state[0]
                else:
                    by.setdefault(self.route[site,j],[]).append(j)
            for p,members in by.items():
                p.put((t,kind,expiry,tuple(members),state),self.c)
        elif dest==site:
            super().deliver(item,kind==SENSOR,site,t)
        else:
            self.route[site,dest].put((t,kind,expiry,dest,state),self.c)

    def arrive(self,t):
        while self.arrivals and self.arrivals[0][0]<=t:
            start,_,src,item=heappop(self.arrivals)
            _,kind,expiry,dest,state=item
            if kind==LOCAL_BATCH:
                self.collect_local(src,item)
                continue
            if kind==SENSOR:
                self.c['samples']+=state[0]
                dest=self.edges[src][1] if self.a.route in ('local','cluster','hybrid') else self.sink
            elif kind==GROUP:
                self.c['groups']+=state[0]*(self.a.spokes-1)
                dest=tuple(i for i in range(self.a.spokes) if i!=src)
            self.forward(src,(start,kind,expiry,dest,state),start)

    def deliver(self,item,up,i,t):
        self.forward(self.edges[i][int(up)],item,t)

    def choose_peer(self,node,t):
        # No remote queue knowledge. Oldest served first among live queues
        # and ACK obligations. Idle status refreshes have lower priority.
        def priority(entry):
            _,_,pipe,rev=entry
            live=(pipe.n or rev.custody.dirty or pipe.reports or
                  pipe.custody.due(t-40000) is not None)
            return not live,pipe.last
        return min(self.outgoing[node],key=priority)[:2]

    def run(self):
        a=self.a
        for beat in range(a.hours*360):
            for at,width,sf,group in calendar(a,beat):
                t=beat*BEAT+at
                self.arrive(t)
                for e,up,l,r in group:
                    if a.route=='pool':
                        e,up=self.choose_peer(e,t)
                    i,j=self.edges[e]
                    pair=((i,l),(j,r))
                    key='up_us' if up else 'hub_us'
                    before=self.c[key]
                    self.send(e,None,up,t,width,sf,pair if up else pair[::-1])
                    elapsed=self.c[key]-before
                    if elapsed:
                        src=i if up else j
                        q=self.cuts[src]
                        q.append((t,elapsed))
                        self.tx_sum[src]+=elapsed
                        while q[0][0]<=t-H-BEAT:
                            self.tx_sum[src]-=q.popleft()[1]
                        self.hub_peak=max(self.hub_peak,self.tx_sum[src])
        self.c['peak_us']=self.hub_peak
        self.c['queue_peak']=max(p.peak for p in self.up+self.down)
        assert self.c['acked']<=self.c['done']<=self.c['dialogs']*6
        assert self.c['collected']<=self.c['samples'] and self.c['groups_done']<=self.c['groups']
        return self.c


def simulate(a,seed):
    return (Star if a.route=='shared' else Fabric)(a,seed).run()


def reference(rate,profile,sense,clear=.98,seeds=SEEDS[:4]):
    """Same timing, eight sources and two RF legs with a returning ACK."""
    from types import SimpleNamespace
    from unittest.mock import patch

    class Endpoints(random.Random):
        def __init__(self,seed):
            super().__init__(seed)
            self.partner=random.Random(seed-7915+723)

        def sample(self,population,k):
            assert len(population)==96 and k==2
            super().sample(population,k)
            pair=self.partner.sample(range(8),2)
            self.partner.randrange(100)
            return pair

    # Only the reference module's workload stream is replaced.
    def stream(key):
        return Endpoints(key) if key-7915 in seeds else random.Random(key)
    with patch.object(chat,'random',SimpleNamespace(Random=stream)):
        row=chat.summary(rate,seeds,profile,2,sense,clear,3)
    return row


def ref_panel():
    for profile in ('62.5/38','250/38','500/38'):
        for sense in (.5,.8):
            for clear in (.98,.95):
                for rate in (60,150,300,450,525,600,750,900,1050,1200,1350,1500,1800,
                             2100,2400,2700,3000,3600,4200,4800,5400,6000,7200):
                    yield rate,profile,sense,clear


def networks():
    for n in (3,4,6,8,9,12):
        for r in range(1,min(n,4)+1):
            yield 'shared',n,r,True
        yield 'shared',n,2,False
        yield 'dedicated',n,2,False
        if n in (4,8,12):
            yield 'dedicated',n,3,False
            for r in (1,2):
                yield 'tiered',n,r,True
        if n%3==0:
            for r in (1,2):
                yield 'peer',n,r,True
                yield 'district',n,r,True
            if n>3:
                yield 'district',n,3,True


def scale():
    for z,n,r,l in networks():
        for seats in (8,16,24,32,48,64,80,96):
            yield Config(n,r,l,round(n*seats*1.2),'seats'+str(seats),6,10,5,z)


def additional():
    for route,sites,radios in [('pool',(3,6,9,12),(1,2)),('local',(6,9,12,18,24),(1,2,3)),
                               ('district',(18,24),(1,2,3))]:
        for n in sites:
            for r in radios:
                for seats in (8,16,24,32,48,64,80,96):
                    yield Config(n,r,True,round(n*seats*1.2),'seats'+str(seats),6,10,5,route)
                if n in (3,6,9,12):
                    yield Config(n,r,True,600,'mixed',24,10,5,route)


def stress():
    for z,n,r,l in [('shared',8,3,True),('tiered',8,2,True),('dedicated',8,2,False),
                    ('peer',3,2,True),('district',9,2,True),('local',12,2,True)]:
        for loss in (5,15):
            yield Config(n,r,l,600,'mixed',12,10,loss,z)
        yield Config(n,r,l,600,'storm',12,10,5,z)


def clusters():
    for n in (6,9,12,18,24):
        for r in range(2,min(n//3,4)+1):
            for seats in (8,16,24,32,48,64,80,96):
                yield Config(n,r,True,round(n*seats*1.2),'seats'+str(seats),6,10,5,'cluster')
    yield from hybrid()


def hybrid():
    for n,r in ((12,3),(12,4),(18,4),(18,5),(24,4),(24,5)):
        for seats in (8,16,24,32,48,64,80,96):
            yield Config(n,r,True,round(n*seats*1.2),'seats'+str(seats),6,10,5,'hybrid')
    for n,r,seats in ((12,3,64),(12,4,96),(18,4,64),(18,5,96),(24,4,48),(24,5,64),(24,5,80)):
        for loss in (5,15):
            yield Config(n,r,True,round(n*seats*1.2),'seats'+str(seats),24,10,loss,'hybrid')


def finalists():
    for z,n,r,l,seats in [('tiered',8,2,True,80),('shared',8,4,True,80),('dedicated',8,2,False,80),
                          ('peer',3,2,True,96),('pool',6,2,True,96),
                          ('cluster',12,3,True,80),('cluster',24,4,True,80),
                          ('local',24,3,True,96),('district',24,3,True,24)]:
        for loss in (5,15):
            yield Config(n,r,l,round(n*seats*1.2),'seats'+str(seats),24,10,loss,z)
    yield from margin()


def margin():
    for z,n,r,l,seats in [('tiered',8,2,True,64),('shared',8,4,True,64),
                          ('shared',8,3,True,48),('shared',8,2,True,24),
                          ('cluster',12,2,True,48),('cluster',24,4,True,64),
                          ('cluster',24,3,True,48),('pool',6,2,True,80),
                          ('local',24,2,True,48),('district',24,3,True,16)]:
        yield Config(n,r,l,round(n*seats*1.2),'seats'+str(seats),24,10,15,z)


def collectors():
    for z,n,r,l,w,rate in [('shared',8,2,True,'mixed',600),('tiered',8,2,True,'venue',922),
                         ('shared',8,3,True,'venue',922),('district',12,2,True,'mixed',600),
                         ('district',24,3,True,'seats96',2765),('hybrid',24,5,True,'seats96',2765),
                         ('pool',6,2,True,'seats96',691)]:
        for mode in COLLECTORS:
            if mode=='core' and z=='shared' and w=='mixed':
                continue
            if mode=='core' and z=='district' and w=='mixed':
                continue
            if mode=='core' and z=='pool':
                continue
            for loss in ((5,15) if mode in ('edge','summary') else (5,)):
                yield Config(n,r,l,rate,w,24,10,loss,z,mode)
    for mode in ('edge','summary','fallback'):
        yield Config(8,2,True,600,'storm',12,10,5,'tiered',mode)


RATES=(300,600,900,1200,1500,1800,2100,2400,2700,3000,3600,4200,4800,5400,6000,7200)


def message_margin():
    # How far can an SF9 star stretch, and which upgrades still help at
    # elevated LoRa loss? Hold the return receipt demand at 100%.
    for n in (4,12):
        for r in (1,2,3,4):
            for x in (60,*RATES):
                yield Config(n,r,rate=x)
    for route,counts in [('shared',(2,3,4)),('tiered',(2,)),('dedicated',(2,))]:
        for r in counts:
            for x in (60,*RATES):
                yield Config(8,r,route!='dedicated',x,loss=15,route=route)


def eight_sites():
    # Same eight traffic sources as the star. Here every pair of towers
    # must have a usable direct SF9 link. Only towers can use these turns.
    for z in ('peer','pool'):
        for r in (1,2):
            for loss in (5,15):
                for ack in (10,100):
                    yield Config(8,r,True,1800,'messages',24,ack,loss,z),SEEDS[:3]
            for x in (60,*RATES):
                yield Config(8,r,True,x,route=z),SEEDS[:4]
            for seats in (8,16,24,32,48,64,80,96):
                yield Config(8,r,True,round(8*seats*1.2),'seats'+str(seats),6,10,5,z),SEEDS[:3]
    for z in ('tiered','dedicated'):
        yield Config(8,2,z=='tiered',1800,'messages',24,10,5,z),SEEDS[:3]
        for x in (60,*RATES):
            yield Config(8,2,z=='tiered',x,ack=10,route=z),SEEDS[:4]


def study():
    yield from eight_sites()
    normal=[(1,True),(2,False),(2,True),(3,True),(4,True)]
    for n in (2,4,8,12):
        for r,l in normal:
            if r-int(not l)>n:
                continue
            for w,x,p in [('messages',1800,100),('messages',1800,10),('mixed',600,10),('venue',600,10)]:
                yield Config(n,r,l,x,w,24,p),SEEDS[:3]
    for r,l in normal:
        for x in (60,*RATES):
            for ack in (10,100):
                yield Config(8,r,l,x,ack=ack),SEEDS[:4]
    for z,ns,rs,l in [('peer',(3,6,9,12),(1,2),True),('district',(3,6,9,12),(1,2,3),True),
                      ('tiered',(4,8,12),(1,2),True),('dedicated',(4,8,12),(2,3),False)]:
        for n in ns:
            for r in rs:
                for w,x,p in [('mixed',600,10),('messages',1800,100),('venue',600,10)]:
                    yield Config(n,r,l,x,w,24,p,5,z),SEEDS[:3]
    for z,n,r,l in [('tiered',8,1,True),('tiered',8,2,True),('dedicated',8,2,False),
                    ('dedicated',8,3,False),('peer',3,1,True),('peer',3,2,True),
                    ('district',9,1,True),('district',9,2,True),('district',9,3,True)]:
        for x in RATES:
            yield Config(n,r,l,x,route=z),SEEDS[:4]
    for a in message_margin():
        yield a,SEEDS[:4]
    for z,n,r,l in [('shared',4,1,True),('shared',8,1,True),('shared',8,2,False),
                    ('shared',8,2,True),('shared',8,3,True),('shared',8,4,True),
                    ('tiered',8,2,True),('dedicated',8,2,False),('peer',3,2,True)]:
        yield Config(n,r,l,1800,'messages',24,100,15,z),SEEDS[:3]
    for recipe in (scale,additional,stress,clusters,finalists,collectors):
        for a in recipe():
            yield a,SEEDS[:3]


def aggregate(a,rows):
    out=dict(vars(a),bus='wifi',seeds=' '.join(str(r['seed']) for r in rows),boards=boards(a),
             clients=sum(population(a.work,i) for i in range(a.spokes)))
    out['collector_nodes']=sum(a.collector!='core' and (population(a.work,i)>=80 or a.work=='storm')
                               for i in range(a.spokes))
    c=sum((Counter(r['c']) for r in rows),Counter())
    hours=len(rows)*a.hours
    scored=out['scored_h']=len(rows)*(a.hours-2)
    out['planned']=6*c['dialogs']
    for k in ('dialogs','done','ten','minute','complete','needed','acked','ack60','served','samples',
              'collected','groups','groups_done','retry','erased','rf_tx','bus_tries','bus_missed',
              'bus_requests','bus_retries','bus_deadline','local_wanted','local_done','local_batches','local_failed'):
        out[k]=c[k]
    for name,den in [('done','planned'),('ten','planned'),('minute','planned'),('complete','dialogs'),
                     ('acked','needed'),('collected','samples'),('groups_done','groups')]:
        out[name+'_pct']=b.pct(c[name],out[den])
    for k in ('acked','ack60'):
        out[k+'_planned_pct']=b.pct(c[k],out['planned']) if a.ack==100 else None
    for k in NAMES:
        out[k+'_drop']=c[k+'_drop']
        out[k+'_expired']=c[k+'_expired']
    out.update(served_h=round(c['served']/scored,3),served_per_radio_h=round(c['served']/scored/boards(a),3),
               local_done_pct=b.pct(c['local_done'],c['local_wanted']),
               local_s_h=round(c['local_us']/hours/SEC,5),
               peak_queue=max(r['c']['queue_peak'] for r in rows),
               peak_tx_s=max(r['c']['peak_us'] for r in rows)/SEC,
               air_s_h=round((c['hub_us']+c['up_us'])/hours/SEC,3),
               bus_s_h=round(c['bus_us']/hours/SEC,4))
    if a.work.startswith('seats'):
        out['passes']=all(out[k] is None or out[k]>=threshold for k,threshold in
                          [('minute_pct',90),('collected_pct',98),('local_done_pct',98),('groups_done_pct',99)])
    else:
        out['passes']=None
    out['license']=sb.idle.LICENSE
    return out


def capacity(rows):
    by={}
    for row in rows:
        if row['hours']==6 and row['work'].startswith('seats'):
            k=tuple(row[x] for x in ('route','spokes','radios','lend','boards'))
            by.setdefault(k,[]).append(row)
    for (route,n,r,l,cost),grid in sorted(by.items()):
        ranked=sorted(grid,key=lambda e:e['clients'])
        best=next((e for e in reversed(ranked) if e['passes']),None)
        clients=best['clients'] if best else 0
        above=next((e for e in ranked if e['clients']>clients),None)
        ans=dict(route=route,spokes=n,radios=r,lend=l,boards=cost,passing_clients=clients,
                 clients_per_radio=round(clients/cost,3),passing_per_spoke=clients//n,
                 next_tested=above['clients'] if above else None)
        for k in ('minute_pct','collected_pct','groups_done_pct'):
            ans[k]=best[k] if best else None
            ans['next_'+k]=above[k] if above else None
        yield dict(ans,license=sb.idle.LICENSE)


def job(args):
    a,seed,read,save=args
    name='-'.join(map(str,(*vars(a).values(),seed)))+'.json'
    if read:
        row=json.loads((read/name).read_text())
        if row['params']!=vars(a) or row['seed']!=seed:
            raise ValueError('mismatched trial '+name)
        return row
    row=dict(params=vars(a),seed=seed,c=simulate(a,seed))
    if save:
        with (save/name).open('x') as f:
            json.dump(row,f)
    return row


def main():
    import csv,sys
    from multiprocessing import Pool
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--study',action='store_true')
    p.add_argument('--compare',action='store_true')
    p.add_argument('--capacity',action='store_true')
    p.add_argument('--route',default='shared',choices=['shared','tiered','peer','pool','dedicated',
                                                       'district','local','cluster','hybrid'])
    p.add_argument('--spokes',type=int,default=8)
    p.add_argument('--radios',type=int,default=2)
    p.add_argument('--split',action='store_true')
    p.add_argument('--acks',type=int,default=100)
    p.add_argument('--rate',type=int,default=1800)
    p.add_argument('--hours',type=int,default=4)
    p.add_argument('--loss',type=int,default=5)
    p.add_argument('--work',default='messages')
    p.add_argument('--collector',choices=COLLECTORS,default='core')
    p.add_argument('--seeds',type=int,nargs='+',default=SEEDS[:3])
    p.add_argument('--workers',type=int,default=1)
    group=p.add_mutually_exclusive_group()
    group.add_argument('--read',type=Path)
    group.add_argument('--save',type=Path)
    a=p.parse_args()
    if a.workers<1 or not 0<=a.acks<=100 or not 0<=a.loss<=100 or a.hours<3 or a.rate<0:
        p.error('invalid workers, ACK percentage, loss, time or rate')
    if a.compare:
        with Pool(a.workers) as pool:
            output=pool.starmap(reference,ref_panel(),chunksize=1)
    else:
        custom=Config(a.spokes,a.radios,not a.split and a.route!='dedicated',a.rate,a.work,
                      a.hours,a.acks,a.loss,a.route,a.collector)
        panel=list(study()) if a.study else [(custom,a.seeds)]
        if a.capacity:
            panel=[v for v in panel if v[0].hours==6 and v[0].work.startswith('seats')]
        if not panel:
            p.error('use --capacity with --study')
        try:
            for cfg in {replace(x,rate=0,hours=4,ack=100,loss=5,collector='core') for x,_ in panel}:
                validate(cfg)
        except (AssertionError,ValueError,KeyError) as exc:
            p.error(str(exc) or 'unsupported radio and route combination')
        if a.save:
            a.save.mkdir(parents=True,exist_ok=True)
        jobs=[(cfg,s,a.read,a.save) for cfg,seeds in panel for s in seeds]
        if len(set(jobs))!=len(jobs):
            p.error('duplicate trial')
        if a.workers>1:
            with Pool(a.workers) as pool:
                it=iter(pool.map(job,jobs,chunksize=1))
        else:
            it=map(job,jobs)
        output=[aggregate(cfg,[next(it) for _ in seeds]) for cfg,seeds in panel]
        if a.capacity:
            output=list(capacity(output))
    writer=csv.DictWriter(sys.stdout,list(output[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(output)


@lru_cache(maxsize=256)
def centers(beat):
    """Public keyed test permutation. Disjoint even/odd sets of 16."""
    from qk_dwell import rank
    key=b'public QK offline IP test'
    pool=set(rank(key,b'parity',0)[16*(beat%2):16*(beat%2+1)])
    return tuple(c for c in rank(key,b'beat',beat) if c in pool)


def channels(a,beat):
    # The first eight indices are available for cell service, including
    # timing. The last eight are common trunk appointments in each area.
    freqs=centers(beat)[8:]
    counts=Counter()
    edges,_=topology(a)
    for j,(start,w,sf,group) in enumerate(calendar(a,beat)):
        band=[]
        for lane,(e,up,_,_) in enumerate(group):
            if a.route in ('local','district','cluster','hybrid'):
                if sf==9:
                    src=edges[e][int(not up)]
                    pos=counts[src]
                    counts[src]+=1
                    assert pos<4
                else:
                    # Spatial reuse only across the three distinct districts.
                    pair=j//4
                    pos=4+lane//3 if a.route=='hybrid' else 4+(lane//3)*(2 if a.radios>1 and a.route!='cluster' else 1)+pair//3
            elif a.route=='tiered':
                pos=4*(sf==9)+(j//4)*len(group)+lane
            else:
                pos=(j//2)*len(group)+lane
            band.append(freqs[pos])
        yield start,w,sf,group,band


def validate(a):
    if not 2<=a.spokes<=24 or not 1<=a.radios<=(5 if a.route=='hybrid' else 4):
        raise ValueError('use 2..24 spokes and 1..4 radios, up to five on hybrid hubs')
    if a.route=='hybrid' and a.radios<2:
        raise ValueError('hybrid needs an extra backbone radio')
    if a.route in ('pool','peer') and a.radios>2:
        raise ValueError('the shared peer cell supports one or two radios per tower')
    if a.route not in ('shared','dedicated') and not a.lend:
        raise ValueError('--split applies to the shared or dedicated star')
    if a.route=='shared' and not a.lend and a.radios<2:
        raise ValueError('a split needs two radios')
    if a.route=='tiered' and (a.radios>2 or a.spokes%2):
        raise ValueError('tiered pairs one short and one long spoke and supports up to two hub radios')
    if a.route=='dedicated' and (a.radios not in (2,3) or a.lend):
        raise ValueError('dedicated needs two or three radios at the hub')
    if a.route=='pool' and a.spokes<3:
        raise ValueError('use at least three sites')
    if not 0<=population(a.work,0)<=96:
        raise ValueError('maximum 96 clients in each edge service area')
    edges,_=topology(a)
    for beat in range(18):
        previous=0
        cost=Counter()
        assert set(centers(beat)).isdisjoint(centers(beat-1))
        for at,width,sf,group,band in channels(a,beat):
            assert previous<=at and at+width<=10*SEC
            assert rf(sf,216)+30000<=width
            previous=at+width
            active=set()
            for (e,up,l,r),center in zip(group,band):
                if a.route=='pool':
                    src=e
                else:
                    i,j=edges[e]
                    assert (i,l) not in active and (j,r) not in active
                    active.update(((i,l),(j,r)))
                    src=i if up else j
                assert max(l,r)<a.radios
                cost[src,center]+=rf(sf,216)
                assert cost[src,center]<=400000
    return True


if __name__=='__main__':
    main()
