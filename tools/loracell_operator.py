#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Offline roaming, sponsored networks and home cells on a four-hub LoRa ring."""
import argparse
from collections import Counter, defaultdict, deque
import csv
from dataclasses import dataclass, replace
import hashlib
import heapq
from multiprocessing import Pool
import random
import sys
from unittest.mock import patch

import loracell_interregion as ir
import loracell_routes as r
from loracell_routes import B, H, S, START, END, HOME, lc, p, t, d, rec, shared

# Hub index is a physical locator. Deliberately reuse network 17 across regions.
DOMAINS=(ir.Domain(8,17),ir.Domain(5,263),ir.Domain(5,17),ir.Domain(5,34))
SEEDS=rec.MATCHED+r.FRESH
LEAVES=tuple(range(8,24))
EDGES=((0,1),(1,2),(2,3),(3,0))
CONTROL=('binding','routing','claim','copy')
LICENSE='CC BY 4.0, Jonathan Yantis'


@dataclass(frozen=True)
class Case(r.Scenario):
    cap:int=2
    resident_dl:bool=True
    interval:int=60             # minutes between moves
    overlap:int=120             # seconds of dual coverage
    history:int=180             # seconds replayed at home on a commit
    level:str='plus'
    boost:bool=False
    pending_history:int=0       # longer window only for DMs lacking a proof at the anchor
    branches:int=0              # number of sponsored domains per 4-device leaf
    homes:bool=False
    devices:int=0               # retain 48 residents at hubs in compact layouts
    refresh:int=0               # minutes, 0 = static delegated prefixes
    claims:str=''               # unsolicited claims from authorized feeder boards


CUT=Case(mode='repair')
SMALL=Case(cap=0,interval=0,homes=True)
CASES={
    'closed':Case(cap=0,interval=0),
    'fixed':Case(interval=0),
    'roam':Case(),
    'cut':CUT,
    'cold':replace(CUT,overlap=0,history=0),
    'no-copy':replace(CUT,history=0),
    'fast':replace(CUT,interval=15),
    'four':replace(CUT,cap=4),
    'room':replace(CUT,level='ten'),
    'retry':replace(CUT,replay=True),
    'light':replace(CUT,level='event'),
    'early':replace(CUT,overlap=300,history=300),
    'protected':replace(CUT,overlap=300,history=300,level='ten',replay=True),
    'mix':replace(CUT,homes=True,branches=2),
    'mix-room':replace(CUT,homes=True,branches=2,level='ten'),
    'mix-light':replace(CUT,homes=True,branches=2,level='event'),
    'mix-early':replace(CUT,homes=True,branches=2,overlap=300,history=300,level='ten',replay=True),
    'boost':replace(CUT,boost=True,replay=True,overlap=180),
    'boost-room':replace(CUT,boost=True,replay=True,overlap=180,level='ten'),
    'mix-boost':replace(CUT,homes=True,branches=2,boost=True,replay=True,overlap=180),
    'mix-boost-room':replace(CUT,homes=True,branches=2,boost=True,replay=True,overlap=180,level='ten'),
    'mix-boost-light':replace(CUT,homes=True,branches=2,boost=True,replay=True,overlap=180,level='event'),
    'home':SMALL,
    'home3':replace(SMALL,devices=3),
    'home4':replace(SMALL,devices=4),
    'duo':replace(SMALL,devices=2,branches=1),
    'compact':replace(CUT,homes=True,devices=4,branches=2,overlap=300),
    'compact-room':replace(CUT,homes=True,devices=4,branches=2,overlap=300,level='ten'),
    'compact-light':replace(CUT,homes=True,devices=4,branches=2,overlap=300,level='event'),
    'compact-one':replace(CUT,homes=True,devices=3,branches=2,overlap=300,level='ten',cap=1),
    'network':replace(SMALL,branches=1,refresh=5),
    'pairs':replace(SMALL,branches=2,refresh=5),
    'singles':replace(SMALL,branches=4,refresh=5),
    'sponsored':replace(SMALL,branches=4),
    'filter':replace(SMALL,branches=4,claims='filter'),
    'spread':replace(SMALL,branches=4,claims='spread'),
}


# Isolate existing sender retry and a longer home history at the same load.
CASES['compact-retry']=replace(CASES['compact-room'],replay=True)
CASES['compact-long']=replace(CASES['compact-room'],history=300)


# Recover a stalled incoming conversation when the subscriber moves later.
CASES['compact-pending']=replace(CASES['compact-room'],pending_history=900)
CASES['compact-pending-light']=replace(CASES['compact-light'],pending_history=900)
CASES['compact-pending-heavy']=replace(CASES['compact'],pending_history=900)


# Matched controls keep both the traffic and the 15-minute outage.
for label in ('cut','mix','compact-room','compact-light','compact-retry'):
    CASES[label+'-fixed']=replace(CASES[label],interval=0)


def path(x,y,alternate=False):
    """One authorized next hop and one preinstalled detour on the 0-3 cut."""
    assert x in t.HUBS and y in t.HUBS and x!=y
    if x>y:
        return path(y,x,alternate)[::-1]
    if (x,y)==(0,3) and not alternate:
        return (0,3)
    return tuple(range(x,y+1))


def delegated(site,slot,count):
    # One contiguous, non-overlapping 16-prefix block per sponsor within a
    # region. Different regions can independently allocate the same block.
    assert site in LEAVES and 0<=slot<count<=4
    hub=t.PARENT[site]
    base=64+16*(hub if hub!=3 else 0)
    return ir.Domain(DOMAINS[hub].region,base+4*(site//4-2)+slot)


def sponsor(domain):
    for h,root in enumerate(DOMAINS):
        if domain==root:
            return h
        first=delegated(8+h,0,4)
        if domain.region==first.region and 0<=domain.network-first.network<16:
            return h
    return None


def owns(site,domain,count):
    return site in LEAVES and any(domain==delegated(site,j,count) for j in range(count))


def route_set(hub,count):
    return {delegated(i,k,count) for i in LEAVES if t.PARENT[i]==hub for k in range(count)}


@dataclass(frozen=True)
class Notice:
    category:str
    key:object
    step:str
    origin:int


@dataclass
class Move:
    u:int
    old:int
    new:int
    start:int
    epoch:int
    state:str='request'
    due:int=0

    @property
    def key(self):
        return self.u,self.epoch


def repair(leg,scenario):
    if not isinstance(leg.body,Notice):
        return base_repair(leg,scenario)
    i=leg.pos
    x,y=leg.path[i:i+2]
    if scenario.mode!='repair' or leg.switches or {x,y}!={0,3}:
        return None
    return r.Leg(leg.body,path(x,y,True)+leg.path[i+2:],0,1)


def pack(q,now,cut,c):
    q.packet=rec.pack(q,now,cut,c)
    return q.packet


def mark_proof(history,original):
    for j,(stamp,kind,obj,confirmed) in enumerate(history):
        if obj is original:
            history[j]=(stamp,kind,obj,True)


def retained(s,kind,age,confirmed):
    return age<s.history*S or (kind==t.tr.DATA and not confirmed and age<s.pending_history*S)


def visitor(post,guests):
    if post.sender in guests:
        return post.sender
    v=next(iter(post.targets.values()))[0]
    return v if v in guests else None


class Router(r.RegionalRouter):
    def control(self,now,n,route,ttl=120*S):
        assert len(route)>1
        self.c[n.category+'_records']+=1
        self.stage_leg(now,t.tr.DATA,now+ttl,(route[-1],),r.Leg(n,route,0))

    def send(self,i,radio,up,now,width,sf,ends=None):
        q=(self.up if up else self.down)[i]
        q.packet=None
        before=self.c['rf_tx']
        super().send(i,radio,up,now,width,sf,ends)
        if before==self.c['rf_tx']:
            return
        core=self.edges[i][0] in t.HUBS
        if q.packet is None:
            self.c['status_us']+=t.tr.rf(sf,52)
            return
        batch=q.packet
        counts=Counter()
        for *_,leg in batch.items:
            if isinstance(leg,r.Leg) and isinstance(leg.body,Notice):
                counts[leg.body.category]+=1
        n=sum(counts.values())
        if n:
            # Remove only these records. Preserve the envelope for a mixed
            # packet. Empty status and any changes to retries are in totals.
            dt=t.tr.rf(sf,batch.size)
            if n<len(batch.items):
                dt-=t.tr.rf(sf,batch.size-48*n)
            for tag,k in counts.items():
                self.c[tag+'_hops']+=k
                self.c[tag+'_us']+=dt*k/n
            self.c['core_control_us' if core else 'feed_control_us']+=dt

    def forward(self,site,now,kind,expiry,targets,body):
        m=self.m
        if kind in (t.tr.DATA,t.tr.RECEIPT) and len(targets)==1:
            u=visitor(body,m.guests)
            dest=targets[0]
            if site==HOME and u is not None and body.sender!=u:
                # The correspondent knows the stable home ID only. Resolve it
                # at its anchor when the actual packet reaches that hub.
                dest=m.directory[u]
                targets=(dest,)
                m.history[u].append((now,kind,body,False))
            if site in t.HUBS and t.PARENT[dest]!=site:
                other=t.PARENT[dest]
                if u is not None:
                    assert HOME in (site,other)
                    assert m.names[u].home==DOMAINS[HOME]
                else:
                    assert m.scenario.homes
                    recipient=next(iter(body.targets.values()))[0]
                    assert site==m.anchor[body.sender] and other==m.anchor[recipient]
                hops=path(site,other,m.scenario.alternate(now))
                self.c['paths']+=1
                self.c['via']+=len(hops)>2
                self.stage_leg(now,kind,expiry,targets,r.Leg(body,hops,0))
                return
            if site==dest and u is not None and body.sender!=u:
                return m.last_hop(body,u,dest,now)
        return super().forward(site,now,kind,expiry,targets,body)

    def deliver(self,item,up,i,now):
        _,kind,expiry,targets,leg=item
        if not isinstance(leg,r.Leg) or not isinstance(leg.body,Notice):
            # Only a real proof arriving on the last inter-hub hop at the
            # anchor can retire the extended history. Never query m.done.
            if (self.m.scenario.pending_history and isinstance(leg,r.Leg)
                    and kind==t.tr.RECEIPT and now<expiry and self.edges[i][int(up)]==HOME
                    and leg.body.sender in self.m.guests):
                mark_proof(self.m.history[leg.body.sender],self.m.originals[leg.body])
            return super().deliver(item,up,i,now)
        edge=self.edges[i] if up else self.edges[i][::-1]
        assert leg.path[leg.pos:leg.pos+2]==edge
        if now>=expiry:
            self.c['notice_expired']+=1
        elif leg.pos+2<len(leg.path):
            self.stage_leg(now,kind,expiry,targets,replace(leg,pos=leg.pos+1))
        else:
            if leg.body.step=='submit':
                assert leg.body.origin==edge[0]
            self.m.notice(leg.body,edge[1],now)


def population(s):
    return 288+16*s.devices if s.devices else 416


def household_counts(case,i):
    n=Operator.scenario.devices
    return (48 if n else 64,24,n or 4)[min(2,i//4)]


class SubscriberDraw(random.Random):
    # Keep a listener in a household even when floor(N/4) would be zero.
    def sample(self,population,k,**opts):
        if k==0 and 2<=len(population)<=3:
            k=1
        return super().sample(population,k,**opts)


class Operator(r.Region):
    def subscribers(self):
        if self.scenario.devices in (2,3):
            with patch.object(t.random,'Random',SubscriberDraw):
                return super().subscribers()
        return super().subscribers()

    def install(self):
        s=self.scenario
        # In the home-extension tests keep the original inter-hub DMs.
        # The historic resident control restricted each to one operator.
        saved=[(o,o.sender,o.targets) for g in self.groups for o in g] if s.homes else []
        super().install()
        for obj,u,v in saved:
            obj.sender,obj.targets=u,v
        self.names={}
        for i,users in enumerate(self.talkers):
            for j,u in enumerate(users):
                if i in LEAVES and s.branches:
                    domain=delegated(i,j%s.branches,s.branches)
                    number=1+j//s.branches
                else:
                    domain=DOMAINS[t.PARENT[i]]
                    number=16384+u
                self.names[u]=ir.Client(domain,number)
        self.directory={u:self.home[u] for u in self.guests}
        self.move_plan=defaultdict(list)
        self.moving={}
        self.offline=set()
        self.block=set()
        self.history={u:deque(maxlen=8) for u in self.guests}
        self.waiting=defaultdict(lambda:deque(maxlen=8))
        self.epochs=Counter()
        self.switches=defaultdict(list)
        self.setup_rng=random.Random(self.a.seed+756331)
        self.log_roam=Counter()
        self.releases=set()
        self.durations=[]
        self.gaps_s=[]
        self.trace=hashlib.sha256()
        for g in self.pairings:
            self.trace.update(str((g[0].born,g[0].sender,g[0].targets,
                                   tuple(self.replies[o][1] for o in g[:-1]))).encode())
        for u,raw in self.guest_bindings.items():
            self.names[u]=ir.Client(DOMAINS[HOME],p.identify(raw,p.HOME)[1])
            self.switches[u].append((0,self.home[u]))
            if s.interval:
                period=s.interval*60*S//B
                # Stagger by triplet, keeping each row's weak/strong mix.
                phase=random.Random(self.a.seed+100*(self.home[u]//4)+self.guests[u]).randrange(period)
                for tick in range(self.first+phase,self.stop,period):
                    self.move_plan[tick].append(u)
        assert len(self.names)==len(set(self.names.values()))
        self.anchor={u:sponsor(name.home) for u,name in self.names.items()}
        assert all(self.anchor[u]==t.PARENT[self.home[u]] for u in self.residents)
        assert len(self.residents)==population(s)
        self.ext_prefixes={i:route_set(i,s.branches) for i in t.HUBS}

    def tx(self,i,us,key):
        before=self.stats[key+'_us']
        super().tx(i,us,key)
        if i in LEAVES:
            self.log_roam['ext_'+key]+=self.stats[key+'_us']-before

    def route(self,obj,site,targets,now):
        if self.scenario.homes and obj.topic in lc.sb.PRIVATE:
            # The study's peering agreement allows DMs and receipts only.
            return rec.Recovery.route(self,obj,site,targets,now)
        return super().route(obj,site,targets,now)

    def issue(self,m,step,now):
        n=Notice('binding',m.key,step,m.new)
        route=(m.new,)+path(t.PARENT[m.new],HOME,self.scenario.alternate(now))
        if step in ('grant','ready'):
            route=route[::-1]
        if step=='release':
            route=path(HOME,t.PARENT[m.old],self.scenario.alternate(now))+(m.old,)
        self.router.control(now,n,route)
        if step!='release':
            m.state=step
            m.due=now+120*S

    def notice(self,n,site,now):
        c=self.log_roam
        if n.category=='copy':
            u,obj=n.key
            self.last_hop(obj,u,site,now)
            return
        if n.category!='binding':
            if n.step=='submit':
                # Local cost is real, even for unallocated routes. A faulty
                # export policy relays claims but never authorizes identities.
                assert t.PARENT[n.origin]==site
                if self.scenario.claims!='spread' and not owns(n.origin,n.key,self.scenario.branches):
                    c['filtered']+=1
                    return
                self.export(site,n,now)
            else:
                c['exports_received']+=1
            return
        u,_=n.key
        if n.step=='release':
            self.releases.add(n.key)
            return
        m=self.moving.get(u)
        if not m or m.key!=n.key or n.step!=m.state:
            c['late_control']+=1
            return
        if n.step=='check':
            assert site==HOME
            self.issue(m,'grant',now)
        elif n.step=='commit':
            assert site==HOME
            if self.directory[u]==m.new:
                self.issue(m,'ready',now)
                return
            assert self.directory[u]==m.old
            self.directory[u]=m.new
            self.issue(m,'ready',now)
            self.issue(m,'release',now)
            # No inference from endpoint reception. Reissue recent sealed
            # inbound DMs and proofs even if the old endpoint heard them.
            for stamp,kind,obj,confirmed in self.history[u]:
                if retained(self.scenario,kind,now-stamp,confirmed) and now<obj.expires:
                    route=path(HOME,t.PARENT[m.new],self.scenario.alternate(now))+(m.new,)
                    self.router.control(now,Notice('copy',(u,obj),'repeat',HOME),route,
                                        min(180*S,obj.expires-now))
        else:
            assert site==m.new and n.step in ('grant','ready')
            m.state='offer' if n.step=='grant' else 'activate'
            m.due=now

    def export(self,hub,n,now):
        # Installed static defaults carry traffic. Advertisements are shadow
        # refreshes. One copy per tree edge, never a copy per recipient.
        msg=replace(n,step='export')
        for route in ((hub,(hub+1)%4,(hub+2)%4),(hub,(hub-1)%4)):
            self.router.control(now,msg,route)

    def maintenance(self,now):
        s=self.scenario
        for i in LEAVES:
            if s.refresh:
                for j in range(s.branches):
                    if (self.tick+7*i+3*j)%(6*s.refresh)==0:
                        name=delegated(i,j,s.branches)
                        assert name in self.ext_prefixes[t.PARENT[i]]
                        n=Notice('routing',name,'submit',i)
                        self.router.control(now,n,(i,t.PARENT[i]))
            if s.claims and (self.tick+i)%6==0:
                unassigned=ir.Domain(DOMAINS[t.PARENT[i]].region,320+(17*i+self.tick//6)%192)
                n=Notice('claim',unassigned,'submit',i)
                self.router.control(now,n,(i,t.PARENT[i]))

    def prepare(self,beat):
        now=self.tick*B
        if self.scenario.homes:
            self.maintenance(now)
        for u in self.move_plan.get(self.tick,()):
            if u in self.moving:
                self.log_roam['skipped']+=1
                continue
            old=self.home[u]
            new=old//4*4+(old%4+1)%3
            self.epochs[u]+=1
            self.moving[u]=Move(u,old,new,now,self.epochs[u])
            self.log_roam['moves']+=1
        self.contact={}
        self.block.clear()
        for u,m in list(self.moving.items()):
            if m.state=='done' and m.due<=now:
                self.switch(m,now)
                continue
            if now>=m.start+self.scenario.overlap*S:
                self.offline.add(u)
            if now<m.due:
                continue
            if m.state in ('check','grant','commit','ready'):
                # Re-send over the actual route. A lost activation reply
                # cannot trigger a second directory commit.
                self.log_roam['timeouts']+=1
                self.issue(m,'check' if m.state in ('check','grant') else 'commit',now)
            elif m.new not in self.contact:
                self.contact[m.new]=m
                self.block.add(u)
        super().prepare(beat)

    def wave_blocked(self,u):
        return u in self.block or super().wave_blocked(u)

    def hears(self,u):
        return u not in self.offline and u not in self.block and super().hears(u)

    def receives(self,u):
        return u not in self.offline and u not in self.block and super().receives(u)

    def wave(self,i,now,n,width,occupied):
        # One complete existing SR wave per attempt, never simultaneous
        # contact with both cells. Other two waves retain ordinary service.
        m=self.contact.pop(i,None)
        if not m:
            return super().wave(i,now,n,width,occupied)
        u=m.u
        c=self.log_roam
        c['reserved_us']+=width
        assert n==1 and self.home[u]==m.old and m.due<=now
        # A target schedule and timing observation are required before TX.
        if (self.setup_rng.random()<self.a.control_loss or
                not self.radio.can_schedule(u) or u in self.forced):
            c['missed']+=1
            return
        kind,raw=ir.encode(self.names[u],DOMAINS[t.PARENT[i]])
        assert ir.decode(kind,raw,DOMAINS[t.PARENT[i]])==self.names[u]
        sf=8
        if self.scenario.boost:
            sf=10 if self.radio.estimate[u]<6 else 9
        self.contact_step(m,i,now,width,len(raw),sf)

    def contact_step(self,m,i,now,width,address_size,sf):
        u,c=m.u,self.log_roam
        uplink=m.state in ('request','proof')
        size={'request':46+address_size,'offer':64,'proof':32,'activate':64}[m.state]
        cost=t.tr.rf(sf,size)
        assert cost+30000<=width and cost<=400000
        if uplink:
            c['access_client_us']+=cost
        else:
            self.tx(i,cost,'mgmt')
            c['access_tower_us']+=cost
        c['access_tx']+=1
        if (self.setup_rng.random()<(self.a.access_loss if uplink else self.a.dl_loss)
                or not self.radio.pass_rf(u,sf,uplink)):
            c['missed']+=1
            return
        at=now+cost+30000
        if m.state=='request':
            self.issue(m,'check',at)
        elif m.state=='offer':
            m.state,m.due='proof',at
            if self.scenario.boost:
                # Turn the reply around inside this same reserved wave.
                self.contact_step(m,i,at,width-cost-30000,address_size,sf)
        elif m.state=='proof':
            self.issue(m,'commit',at)
        else:
            assert m.state=='activate'
            m.state,m.due='done',at

    def trunk(self,role,start,width):
        if not self.scenario.boost:
            return super().trunk(role,start,width)
        if role[:2]==('return','MR') and self.scenario.homes:
            # Give all 64 hub residents a turn in the spare bitmap rotation.
            # The original recovery experiment used a fixed 48-client roster.
            for i in t.HUBS:
                if (self.tick%6==0 or self.sizes[i]>=111 or role[2] in self.return_snapshot[i]
                        or i in self.vacant['MR',role[2]] or i in self.turns_now.get(('MR',role[2]),{})):
                    continue
                users=sorted(self.talkers[i])
                u=users[(6*self.tick+role[2])%len(users)]
                if (self.clean(u) and u not in self.sent and u not in self.primary
                        and u not in self.fallback and self.hears(u)):
                    self.upload(u,start,width,express_sf=8)
            return super(rec.RecoveryOps,self).trunk(role,start,width)
        if role[:2]!=('fast','MR') or self.tick%2:
            return super().trunk(role,start,width)
        # Trade three SF8 contention positions for one SF10 every other beat.
        # Admission uses only transmitter-visible queue age and link estimate.
        assert width>=t.tr.rf(10,72)+30000
        for i in t.HUBS:
            contenders=[]
            for u in sorted(self.pending[i]):
                if (u in self.sent or u in self.primary or u in self.fallback
                        or self.retry[u]>self.tick or not self.clean(u) or not self.source[u]):
                    continue
                obj=self.source[u][0]
                if (obj.topic in lc.sb.PRIVATE and obj.born<=start<obj.expires and
                        (self.radio.estimate[u]<0 or start-obj.born>=3*B) and self.hears(u)):
                    contenders.append(u)
            if contenders:
                self.tune(i,3 if role[2]==0 else 5)
            for u in contenders:
                self.upload(u,start,width,express_sf=10,collision=len(contenders)>1)

    def last_hop(self,obj,u,site,now):
        if now>=obj.expires:
            return
        if site!=self.home[u]:
            if site==self.directory[u]:
                if len(self.waiting[u])==8:
                    self.log_roam['buffer_full']+=1
                self.waiting[u].append((obj,site,now))
            else:
                self.log_roam['stale_data']+=1
            return
        if site in obj.arrived:
            return
        obj.targets={site:(u,)}
        obj.arrived.add(site)
        obj.at_cell=now
        self.enqueue_dl(t.b.Delivery(obj,site),now,0)

    def switch(self,m,now):
        u,old,new=m.u,m.old,m.new
        assert self.directory[u]==new and self.home[u]==old
        # Exchange an unused seat. The handset keeps its FIFO, identity,
        # tier, power and slow fading. Retire old paging and repair work.
        v=next(v for v in self.users[new] if v not in self.names)
        a,b=self.users[old].index(u),self.users[new].index(v)
        self.users[old][a],self.users[new][b]=v,u
        self.home[u],self.home[v]=new,old
        self.buckets[old,self.phase[u],self.bucket[u]].discard(u)
        self.bucket[u]=b%7
        self.buckets[new,self.phase[u],self.bucket[u]].add(u)
        self.cached[u]=new
        self.talk[old].pop(u,None)
        self.confirmed.pop(u,None)
        self.pending[old].discard(u)
        self.request[old].pop(u,None)
        self.last[u],self.fail[u],self.retry[u]=-100,0,self.tick
        if self.source[u]:
            self.pending[new].add(u)
        def stale(o):
            return o.topic in lc.sb.PRIVATE and next(iter(o.targets.values()))[0]==u
        for q in self.dl[old],self.scheduled[old],self.robust_dl[old]:
            q[:]=[x for x in q if not stale(x[-1].post)]
            heapq.heapify(q)
        for job in list(self.feedback[old]):
            if stale(job.post):
                del self.feedback[old][job]
        for table in self.outstanding[old],self.books[old],self.proof_cache[old]:
            for o in list(table):
                if stale(o) or o.sender==u:
                    del table[o]
        self.offline.discard(u)
        del self.moving[u]
        self.switches[u].append((now,new))
        self.durations.append((now-m.start)//S)
        self.gaps_s.append(max(0,self.durations[-1]-self.scenario.overlap))
        for obj,site,at in self.waiting.pop(u,()):
            self.last_hop(obj,u,site,max(now,at))


base_repair=r.repaired


def measure(m,name,seed):
    c=Counter()
    trace=hashlib.sha256()
    groups=('resident','guest','peer','internal','transition','home_leaf','backbone','busy','local_branch')
    for group,series in [('resident',m.groups),('guest',m.pairings)]:
        for posts in series:
            o=posts[0]
            if not START<=o.born<END:
                continue
            stop=o.born+H
            tags=[group]
            if group=='guest':
                u=visitor(o,m.guests)
                at=max(site for site in m.switches[u] if site[0]<=o.born)[1]
                tags.append('peer' if t.PARENT[at]==0 else 'internal')
                if any(o.born-180*S<=when<o.born+360*S for when,_ in m.switches[u][1:]):
                    tags.append('transition')
            else:
                trace.update(str((o.born,o.sender,o.targets,tuple(m.replies[x][1] for x in posts[:-1]))).encode())
                x,y=(m.home[x.sender] for x in posts[:2])
                if x in LEAVES or y in LEAVES:
                    tags.append('home_leaf')
                    if x==y:
                        tags.append('local_branch')
                if t.PARENT[x]!=t.PARENT[y]:
                    tags.append('backbone')
                if t.PARENT[x]==0:
                    tags.append('busy')
            confirmed=0
            for obj in posts:
                sent=obj in m.generated and obj.born<stop
                got=m.done.get(obj.serial,stop) if sent else stop
                ack=m.receipts.get(obj)
                proof=m.done.get(ack.serial,stop) if ack else stop
                if proof<stop:
                    assert obj.born<got<proof and ack.heard=={obj.sender}
                    confirmed+=1
                for tag in tags:
                    c[tag+'_planned']+=1
                    c[tag+'_delivered']+=got<stop
                    c[tag+'_verified']+=proof<stop
                    c[tag+'_10']+=got<stop and got-obj.born<=B
                    c[tag+'_60']+=got<stop and got-obj.born<=60*S
                    c[tag+'_proof180']+=proof<stop and proof-obj.born<=180*S
            for tag in tags:
                c[tag+'_complete']+=confirmed==6
    assert c['guest_planned']==24*len(m.guests)
    for o,users in m.resident_groups.items():
        if START<=o.born<END:
            c['listeners']+=len(users)
            c['heard']+=len(o.heard & users)
    for u,at in m.issued:
        if START<=at<END:
            c['samples']+=1
            c['landed']+=(u,at) in m.landed
    for o in m.alarms:
        if START<=o.born<END:
            c['alarms']+=1
            c['alarms_done']+=m.alarm_done.get(o,o.expires)<o.expires
    assert c['samples']==population(m.scenario)*40
    c.update(m.log_roam)
    c.update(m.router.c)
    c['finished']=len(m.durations)
    c['interrupted']=sum(x>0 for x in m.gaps_s)
    c['releases']=len(m.releases)
    c['tower_us']=sum(m.air_by_board.values())
    c['backhaul_us']=m.stats['relay_us']
    c['access_base_us']=sum(m.stats[k+'_us'] for k in ('mgmt','page','grant'))-c['access_tower_us']
    c['peak_us']=m.peak
    c['peak_queue']=max(q.peak for q in m.router.routes.values())
    c['replay_peak']=max((len(v) for v in m.history.values()),default=0)
    c['roam_open']=len(m.moving)
    c['stuck']=sum(m.stop*B-v.start>300*S for v in m.moving.values())
    c['leaf_us']=sum(m.air_by_board[i,0] for i in LEAVES)
    assert c['leaf_us']==sum(c['ext_'+k] for k in ('grant','page','mgmt','relay','down'))
    assert c['moves']==c['finished']+len(m.moving) and not c['cache_full']
    columns=[tag+'_'+k for tag in groups for k in ('planned','verified','delivered','10','60','proof180','complete')]
    columns+=[tag+'_'+k for tag in CONTROL for k in ('records','hops','us')]
    columns+=('listeners heard samples landed alarms alarms_done moves finished skipped timeouts interrupted '
              'releases missed stale_data late_control notice_expired filtered exports_received paths via '
              'access_tx access_client_us access_tower_us reserved_us core_control_us feed_control_us '
              'access_base_us status_us tower_us backhaul_us border_us leaf_us peak_us failed_tx cache_peak '
              'ext_grant ext_page ext_mgmt ext_relay ext_down peak_queue replay_peak roam_open stuck buffer_full').split()
    return dict(case=name,seed=seed,level=m.scenario.level,radios=m.test.boards,visitors=len(m.guests),
                prefixes=len({v.home for v in m.names.values()}),**{k:round(c[k]) for k in columns},
                setup_seconds=' '.join(map(str,m.durations)),resident_trace=trace.hexdigest(),
                guest_trace=m.trace.hexdigest(),license=LICENSE)


def simulate(args):
    name,seed=args
    s=CASES[name]
    plan='range4'
    spec=replace(shared.PLANS[plan],gather=True)
    with (patch.object(p,'network',r.network),patch.object(shared,'GRAPHS',tuple(t.ROUNDS)),
          patch.object(shared,'Ledger',Router),patch.object(r,'repaired',repair),
          patch.object(Operator,'scenario',s),patch.object(Operator,'pact',p.Policy(s.cap)),
          patch.object(shared,'Packed',Operator),patch.dict(shared.PLANS,{plan:spec}),
          patch.object(Operator,'recovery_config',rec.POLICIES['resend' if s.replay else 'mask']),
          patch.object(rec.Queue,'next_packet',pack),patch.dict(t.LOADS,rec.dl.LEVELS),
          patch.object(lc.load,'demand',d.demand),
          patch.object(shared.Shared,'clients_at',household_counts if s.homes else shared.Shared.clients_at)):
        m=shared.run_model(plan,s.graph,s.level,seed)
        return measure(m,name,seed)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--workers',type=int,default=1)
    cli.add_argument('--cases',choices=CASES,nargs='+',default=list(CASES))
    cli.add_argument('--seeds',nargs='+',type=int,default=SEEDS)
    a=cli.parse_args()
    if not __debug__ or a.workers<1 or len(set(a.seeds))!=len(a.seeds):
        cli.error('Use assertions, distinct seeds and positive workers')
    jobs=[(name,seed) for name in a.cases for seed in a.seeds]
    with Pool(a.workers,maxtasksperchild=5) as pool:
        w=None
        for record in pool.imap(simulate,jobs):
            if w is None:
                w=csv.DictWriter(sys.stdout,list(record),lineterminator='\n')
                w.writeheader()
            w.writerow(record)
            sys.stdout.flush()


if __name__=='__main__':
    main()
