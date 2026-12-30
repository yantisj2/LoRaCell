#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Generated data CC BY 4.0.
"""Same-region mobility on the complete mixed QK scheduler. Offline only."""
import argparse
from collections import Counter,defaultdict,deque
from dataclasses import dataclass,field
import heapq
import json
from pathlib import Path
import random
from unittest.mock import patch

import qk_reply as frame
import qk_roam_policy as roam
from qk_reply import b,sb,conv,HOUR
from qk_causal import audit

BEAT=b.BEAT
PRIVATE=sb.PRIVATE
SEEDS=sb.s.SEEDS
CASES=('staggered','crowd','hot','crossing')
MODES=('stay','old','cut','forward','resume','spread','extend','spread180')
RECONCILE=('old','resume','spread','extend','spread180')
LONG_HISTORY=('extend','spread180')
PATHS=('radio','hybrid','ip')
LOADS={'resident':1152,'busy':1800}


@dataclass
class Traveler:
    user:int
    index:int
    origin:int
    sr:int
    visits:list
    home_db:float
    inside_db:float
    fade:float=0.
    shadow:float=0.
    hits:int=0
    last:int=-100
    retry:int=0
    generation:int=0
    vacancy:int=-1
    request:object=None
    changes:list=field(default_factory=list)
    recent:deque=field(default_factory=deque)
    groups:list=field(default_factory=list)


@dataclass(eq=False)
class Transfer:
    u:int
    src:int
    dst:int
    born:int
    phase:str='intent'
    returning:bool=False
    switched:bool=False
    confirmed:set=field(default_factory=set)

    @property
    def end(self):
        return self.born+(30 if self.returning else 12)


def tracks(m,case):
    """Same movement distribution as qk_roam_policy. Keep each client's identity."""
    m.mobiles={}
    m.areas={}
    for area,sr in enumerate(m.sites['SR']):
        lr=m.bridge.parent[sr]
        mr=m.bridge.parent[lr]
        g=random.Random(m.a.seed*200+area)
        choose=random.Random(m.a.seed+360501+area)
        candidates={i:choose.sample(m.talkers[i],len(m.talkers[i])) for i in (lr,mr)}
        group=[]
        for j in range(18 if case=='staggered' else 36):
            origin=mr if j%3 else lr
            u=candidates[origin].pop()
            visits=[]
            for t in (0,720):
                start=t+(g.randrange(90,300) if case=='staggered' else 150+g.randrange(6))
                visits.append((start,start+(g.randrange(145,310) if case=='staggered' else 260)))
            x=Traveler(u,j,origin,sr,visits,g.uniform(7,16),g.uniform(9,20))
            m.mobiles[u]=x
            group.append(x)
        m.areas[sr]=(g,group)


def target(p):
    return next(iter(p.targets.values()))[0]


def regroup(p,home):
    by_site=defaultdict(list)
    for members in p.targets.values():
        for u in members:
            by_site[home[u]].append(u)
    p.targets={i:tuple(members) for i,members in by_site.items()}


def channel(x,t,g):
    start,end=x.visits[t//720]
    f=max(0,min(1,(t-start+18)/18,(end+18-t)/18))
    x.fade=.88*x.fade+g.gauss(0,1.)
    x.shadow=.88*x.shadow+g.gauss(0,.8)
    home=x.home_db+x.shadow-2*f
    near=-15+(x.inside_db+15)*f+x.fade
    return home,near,home+g.gauss(0,2),near+g.gauss(0,2),g.random()


class Mobile(frame.Reply):
    def experiment(self,case,mode,path,load,extra,cap=112,pace=3):
        self.case,self.motion,self.path,self.load_name=case,mode,path,load
        self.extra,self.cap,self.pace=extra,cap,pace
        self.c=Counter()
        self.origin=self.home.copy()
        self.role={i:x['role'] for i,x in enumerate(self.cells)}
        self.visitor_posts=set()
        self.setup_case(load,'short',LOADS[load],6)
        self.native_reserve=self.reserve.copy()
        self.reserved=Counter()
        self.occupied=Counter()
        self.positions={u:j for seats in self.users for j,u in enumerate(seats)}
        self.sampling=defaultdict(list)
        for u,x in self.mobiles.items():
            self.sampling[self.positions[u]//b.PRIMARY[self.role[x.origin]]].append(u)
        self.due=defaultdict(list)
        self.next_entry=Counter()
        self.cursor=Counter()
        self.probes=[]
        self.probe_rng=random.Random(self.a.seed+86521)
        self.mute=Counter()
        self.boundary=set()
        self.hand=random.Random(self.a.seed+43408)
        self.ledger=defaultdict(Counter)
        self.sr_ip={s for n,s in enumerate(self.sites['SR']) if path=='ip' or path=='hybrid' and n%2==0}
        # An IP-backed SR is a hub. Its old radio turns stay in the
        # schedule as silent intervals to compare identical frame geometry.
        if self.sr_ip:
            self.bridge.hubs.update(self.sr_ip)
            for s in self.sr_ip:
                del self.bridge.parent[s]
            self.bridge.rebuild()
        return self

    def load(self,rates,pattern,burst,participants=None):
        super().load(rates,pattern,burst,participants)
        tracks(self,self.case)
        # Additional conversations between a visitor and an SR resident.
        # Timings, endpoint identities and think times are identical by mode.
        g=random.Random(self.a.seed+67012)
        for sr,(_,group) in self.areas.items():
            for visit in range(2):
                for k in range(self.extra//3):
                    x=g.choice(group)
                    start,end=x.visits[visit]
                    a,buddy=x.user,g.choice(participants[sr])
                    if g.randrange(2):
                        a,buddy=buddy,a
                    t=self.first*BEAT+g.randrange(start*BEAT,(end-12)*BEAT)
                    for j in range(6):
                        if j:
                            t+=g.choice((5,10,15,20,30,45,60,90))*b.SECOND
                        p=b.Post(t,a,'routed',{self.home[buddy]:(buddy,)},0,t+HOUR)
                        self.visitor_posts.add(p)
                        self.traffic[t//BEAT].append(p)
                        a,buddy=buddy,a
        return self

    def reserve_move(self,x,dest):
        u=x.user
        if len(self.source[u])>=15:
            return
        tr=Transfer(u,self.home[u],dest,self.tick)
        tr.returning=dest==x.origin and self.motion!='old'
        x.request=tr
        self.c['started']+=1
        self.control_post(tr,'intent')

    def control_post(self,tr,kind):
        # Each intent and confirmation uses a full 40-byte object in the
        # normal source queue. The admission offer uses an actual downlink.
        p=b.Post(self.tick*BEAT,tr.u,'admission',{tr.dst:(tr.u,)},-1,tr.end*BEAT)
        p.tr,p.step=tr,kind
        tr.phase=kind
        if kind=='offer':
            offer_site=tr.dst if tr.returning else tr.src
            p.targets={offer_site:(tr.u,)}
            self.enqueue_dl(b.Delivery(p,offer_site),self.tick*BEAT,0)
        else:
            if len(self.source[tr.u])>=16:
                self.abort(tr)
                return
            if not tr.returning:
                self.source[tr.u].append(p)
                self.pending[tr.src].add(tr.u)
            if kind=='confirm' and self.motion in RECONCILE:
                # Model a high-water ID and 32 receive bits, snapshotted
                # on the client before the confirm packet is sent.
                recent=self.mobiles[tr.u].recent
                tr.confirmed={d.post for d in list(recent)[-32:] if tr.u in d.post.heard}
        self.c[kind]+=1

    def abort(self,tr):
        x=self.mobiles[tr.u]
        if x.request is not tr:
            return
        if tr.phase!='intent' and tr.dst==x.sr:
            self.reserved[x.sr]-=1
        x.request=None
        x.retry=self.tick+self.hand.randint(2,6)
        self.c['aborts']+=1
        fifo=self.source[x.user]
        for p in list(fifo):
            if getattr(p,'tr',None) is tr:
                fifo.remove(p)

    def advance(self,tr,step):
        u=tr.u
        x=self.mobiles[u]
        if tr is not x.request or self.tick>=tr.end or tr.phase!=step:
            return
        if step.startswith('polled_'):
            tr.phase=step=step[7:]
        if step=='intent':
            if tr.dst==x.sr:
                if self.full(x.sr) or self.next_entry[x.sr]>self.tick or self.held_sr(x.sr):
                    self.c['rejected']+=1
                    self.abort(tr)
                    return
                self.reserved[x.sr]+=1
                self.next_entry[x.sr]=self.tick+self.pace
            # The candidate authorizes the offer over the reverse route.
            p=b.Post(self.tick*BEAT,u,'admission',{tr.src:(u,)},-1,tr.end*BEAT)
            tr.phase=p.step='return'
            p.tr=tr
            self.route(p,tr.dst,(tr.src,),self.tick*BEAT)
        elif step=='return' and tr.returning:
            # The home tower contacts the last SR owner and receives a
            # fence acknowledgement on the ordinary reverse trunk.
            p=b.Post(self.tick*BEAT,u,'admission',{tr.dst:(u,)},-1,tr.end*BEAT)
            tr.phase=p.step='fenced'
            p.tr=tr
            self.route(p,tr.src,(tr.dst,),self.tick*BEAT)
        elif step in ('return','fenced'):
            self.control_post(tr,'offer')
        elif step=='accepted':
            if self.case=='crossing':
                # Additional independent local post at grant acceptance.
                # Lose data downlinks (not the control handshake) for 30 s.
                candidates=[v for v in self.users[tr.src] if v in self.enrolled and v!=u]
                sender=self.probe_rng.choice(candidates)
                p=b.Post(self.tick*BEAT,sender,'local',{tr.src:(u,)},0,self.tick*BEAT+HOUR)
                p.trigger=tr
                self.probes.append(p)
                self.arrive(p)
                self.mute[u]=self.tick+3
            self.control_post(tr,'confirm')
        elif step=='confirm':
            home,near,a,z,rx=self.observations[u]
            # New timing and authenticated target admission are required
            # at cutover. A missing target observation leaves the old lease.
            target=near if tr.dst==x.sr else home
            if target<0 or rx<.05 or tr.dst==x.sr and (z<5 or self.held_sr(x.sr)):
                self.abort(tr)
                return
            self.switch(x,tr)

    def full(self,s):
        return 96+self.occupied[s]+self.reserved[s]>=self.cap

    def held_sr(self,s):
        return self.case=='hot' and 140<=(self.tick-self.first)%720<275

    def scan(self):
        t=self.tick-self.first
        self.observations={}
        self.boundary.clear()
        for s,(g,group) in self.areas.items():
            for x in group:
                self.observations[x.user]=channel(x,t,g)
        for tr,step in self.due.pop(self.tick,()):
            self.advance(tr,step)
        for u,x in self.mobiles.items():
            home,near,a,z,rx=self.observations[u]
            sr=self.home[u]==x.sr
            margin=near if sr else home
            req=max(b.q.THRESH[self.cells[self.home[u]]['sf']]+3,b.q.THRESH[7])
            self.radio.power[u]=req+margin
            self.radio.estimate[u]=z if sr else a
            self.radio.shadow[u]=0.
            self.radio.last[u]=self.tick
            self.c['stranded']+=sr and near<0
            role=self.role[x.origin]
            self.c[role+'_mobile_beats']+=1
            self.c[role+'_away']+=sr and u not in self.boundary
            self.c['viable']+=near>=8
            self.c['offload']+=near>=8 and sr and u not in self.boundary
            if self.motion=='stay':
                continue
            if x.request:
                if self.tick>=x.request.end:
                    self.abort(x.request)
                else:
                    continue
            if u in self.boundary or (t+x.index)%(1 if sr and z<6 else 3):
                continue
            dest=x.origin if sr else x.sr
            self.c['scan_us']+=b.q.rf(self.frame['grant_sf'][self.role[dest]],152 if not sr else 111)
            if rx<.05 or (home if sr else near)<0 or not ((a>=4 and z<6) if sr and self.motion!='old' else roam.desire('ticket',sr,a,z)):
                x.hits=0
                continue
            x.hits+=1
            if x.hits<2 or self.tick<x.retry or (self.tick-x.last<9 and (z if sr else a)>=3):
                continue
            # Optional entry into a crowded venue can wait for a local
            # seat's turn in a six-minute cycle. Never gate a return.
            if not sr and self.motion in ('spread','spread180') and t//3%12!=(self.positions[u]+7*x.origin)%12:
                continue
            if not sr and (self.full(x.sr) or self.held_sr(x.sr) or self.tick<self.next_entry[x.sr]):
                x.retry=self.tick+self.hand.randint(1,4)
                self.c['wait']+=1
                continue
            self.reserve_move(x,dest)

    def prepare(self,beat):
        self.scan()
        # Home sampling phase is immutable. Slot ownership can change.
        if beat in b.ROWS:
            for u in self.sampling[b.ROWS[beat]]:
                queue=self.records[u]
                if len(queue)==4:
                    queue.popleft()
                    self.stats['sensor_overwritten']+=1
                queue.append(self.tick*BEAT)
                self.stats['samples']+=1
                self.radio.sensors[self.radio.tier[u]+'_samples']+=1
                self.c['mobile_samples']+=1
        self.enrolled.difference_update(self.mobiles)
        super().prepare(beat)
        self.enrolled.update(self.mobiles)
        for i,slots in self.special.items():
            self.special[i]=[j for j in slots if self.primaries[i][j] not in self.enrolled]
        for u,x in self.mobiles.items():
            if x.request:
                self.check.add(u)
                self.listen.add(u)
        # One exclusive return poll rotated across the known away roster
        # when a home primary is vacant. No active sensor loses its seat.
        if beat in b.ROWS:
            roster=defaultdict(list)
            for u,x in self.mobiles.items():
                if self.home[u]==x.sr and self.motion!='old':
                    roster[x.origin].append(u)
            for site,users in roster.items():
                free=[u for u in [self.zero[site]]+self.primaries[site] if u not in self.enrolled]
                if not free:
                    continue
                # A previously authenticated return request may be assigned
                # a priority confirmation. All other positions rotate.
                u=users[self.cursor[site]%len(users)]
                confirms=[v for v in users if self.mobiles[v].request and
                          self.mobiles[v].request.phase=='confirm']
                if confirms:
                    u=confirms[0]
                else:
                    self.cursor[site]+=1
                self.c['polls']+=1
                tr=self.mobiles[u].request
                if tr and tr.phase in ('intent','confirm'):
                    self.home_poll(tr)
        assert all(self.occupied[s]+self.reserved[s]<=self.cap-96 for s in self.areas)

    def home_poll(self,tr):
        u=tr.u
        role=self.role[tr.dst]
        home,_,a,_,rx=self.observations[u]
        if home<0 or rx<.05 or u in self.forced:
            return
        # Only admission control on the target, no payload authority.
        # Suppress application traffic on the old cell for this beat.
        self.boundary.add(u)
        sf=self.cells[tr.dst]['sf']
        dur=b.q.rf(sf,48 if tr.phase=='intent' else 32)
        assert dur<=b.q.rf(sf,88)
        c=self.ledger[role]
        c['home_us']+=dur
        c['home_tx']+=1
        if self.hand.random()>=.10:
            tr.phase='polled_'+tr.phase
            self.due[self.tick+1].append((tr,tr.phase))

    def hears(self,u):
        return u not in self.boundary and super().hears(u)

    def receives(self,u):
        return u not in self.boundary and super().receives(u)

    def switch(self,x,tr):
        u,old,new=x.user,tr.src,tr.dst
        assert self.home[u]==old and tr is x.request
        if new==x.sr:
            self.reserved[new]-=1
            self.occupied[new]+=1
            x.vacancy=next(v for v in self.users[new] if v not in self.enrolled)
            self.c['entries']+=1
        else:
            self.occupied[old]-=1
            self.c['returns']+=1
        v=x.vacancy
        a,j=self.positions[u],self.positions[v]
        assert self.users[old][a]==u and self.users[new][j]==v
        self.users[old][a],self.users[new][j]=v,u
        self.home[u],self.home[v]=new,old
        self.positions[u],self.positions[v]=j,a
        self.reserve.discard(u)
        if new==x.origin and u in self.native_reserve:
            self.reserve.add(u)
        if u in self.clients:
            self.by_role[self.role[old]].discard(u)
            self.by_role[self.role[new]].add(u)
            self.buckets[old,self.phase[u],self.bucket[u]].discard(u)
            self.bucket[u]=j%7
            self.buckets[new,self.phase[u],j%7].add(u)
        self.cached[u]=new
        self.talk[old].pop(u,None)
        self.last[u]=-100
        self.fail[u]=0
        self.retry[u]=self.tick+1
        self.pending[old].discard(u)
        self.request[old].pop(u,None)
        if self.source[u]:
            self.pending[new].add(u)
        self.confirmed.pop(u,None)
        self.boundary.add(u)
        x.changes.append(self.tick)
        self.c['moves']+=1
        self.c['reversals']+=self.tick-x.last<18
        self.c['wait_ticks']+=self.tick-tr.born
        self.c['max_seats']=max(self.c['max_seats'],96+self.occupied[x.sr])
        x.request=None
        x.hits=0
        x.last=self.tick
        x.generation+=1
        tr.switched=True
        self.rebind(x,tr)

    def rebind(self,x,tr):
        # Remove old per-seat work. Old generations may neither transmit nor
        # generate repair requests on behalf of the new binding.
        u,src,dst=x.user,tr.src,tr.dst
        prior=list(x.recent)
        x.recent.clear()
        for queue in (self.dl[src],self.scheduled[src],self.robust_dl[src]):
            queue[:]=[job for job in queue if not self.addressed(job[3],u)]
            heapq.heapify(queue)
        for d in list(self.feedback[src]):
            if self.addressed(d,u):
                del self.feedback[src][d]
        for d in prior:
            p=d.post
            if p.expires<=self.tick*BEAT:
                continue
            # Never use simulated recipient success to decide whether to
            # forward. A live queue entry, a received repair request and
            # an explicit reconciliation bitmap are tower-visible evidence.
            queued=d.copies==0 or d.requested
            recent=self.tick*BEAT-d.first_seen<=(18 if self.motion in LONG_HISTORY else 6)*BEAT
            forward=self.motion!='cut' and (queued or self.motion in RECONCILE and recent)
            if self.motion in RECONCILE and p in tr.confirmed:
                self.c['bitmap_hit']+=1
                forward=False
            if forward:
                self.redirect(p,src,dst,self.tick*BEAT)
            elif not p.heard:
                self.c['abandoned']+=1
        for p in x.groups:
            if u in p.targets.get(src,()):
                p.targets[src]=tuple(v for v in p.targets[src] if v!=u)
                if dst in p.targets and u not in p.targets[dst]:
                    p.targets[dst]+= (u,)
        x.groups[:]=[p for p in x.groups if p.expires>self.tick*BEAT]

    @staticmethod
    def addressed(d,u):
        return d.post.topic in PRIVATE and sb.target(d)==u

    def redirect(self,p,old,new,now):
        self.c['forwarded']+=1
        self.c['forward_duplicate']+=bool(p.heard)
        u=target(p)
        p.targets={new:(u,)}
        p.arrived.clear()
        self.route(p,old,(new,),now)

    def arrive(self,p):
        regroup(p,self.home)
        if p.topic not in PRIVATE:
            for ids in p.targets.values():
                for u in ids:
                    if u in self.mobiles:
                        self.mobiles[u].groups.append(p)
                        if u!=p.sender:
                            self.c['mobile_group_wanted']+=1
        super().arrive(p)

    def route(self,p,site,targets,now):
        if p.topic=='admission':
            if self.mobiles[p.tr.u].request is not p.tr:
                return
            edge=self.bridge.next.get((site,targets[0]))
            if edge:
                due=now+(self.a.ip_ms*1000 if site!=edge[0] else 0)
                self.forward(edge,due,(p,targets),p.expires)
            else:
                ready=now+(self.a.ip_ms*1000 if site!=targets[0] else 0)
                self.due[ready//BEAT+1].append((p.tr,p.step))
            return
        if p.topic in PRIVATE:
            u=target(p)
            if not hasattr(p,'uploaded'):
                p.uploaded=now
                targets=(self.home[u],)
                p.targets={targets[0]:(u,)}
            dest=targets[0]
            if self.home[u]!=dest and not self.bridge.next.get((site,dest)):
                self.c['stale_route']+=1
                if self.motion!='cut':
                    self.redirect(p,dest,self.home[u],now+(0 if site==dest else self.a.ip_ms*1000))
                return
        super().route(p,site,targets,now)

    def enqueue_dl(self,d,due,priority):
        if d.post.topic in PRIVATE and not hasattr(d,'first_seen'):
            u=target(d.post)
            if u in self.mobiles:
                d.first_seen=due
                items=self.mobiles[u].recent
                items.append(d)
                while items and items[0].post.expires<=due:
                    items.popleft()
        super().enqueue_dl(d,due,priority)

    def receive_down(self,d,pri,t,center,sf,bad,outcomes):
        p=d.post
        if p.topic=='admission':
            u=p.tr.u
            self.private[d.site]+=1
            if p.tr is not self.mobiles[u].request:
                return
            if u not in outcomes:
                if p.tr.returning:
                    home,_,a,_,rx=self.observations[u]
                    outcomes[u]=home>=0 and rx>=.05 and u not in self.forced and self.hand.random()>=.06
                else:
                    outcomes[u]=self.receives(u) and self.down.random()>=self.a.dl_loss and self.radio.pass_rf(u,sf,False)
            if not bad and outcomes[u]:
                p.tr.phase='accepted'
                self.due[self.tick+1].append((p.tr,'accepted'))
            elif t+BEAT<p.expires:
                self.c['offer_retry']+=1
                self.enqueue_dl(d,t+BEAT,1)
            return
        if p.topic in PRIVATE:
            assert self.home[target(p)]==d.site
            self.c['duplicate_air']+=bool(p.heard)
            if self.tick<self.mute[target(p)]:
                outcomes[target(p)]=False
        super().receive_down(d,pri,t,center,sf,bad,outcomes)

    def trunk(self,role,start,width):
        if self.sr_ip and role.strip('<>')=='SR':
            saved=self.sites['SR']
            self.sites['SR']=[i for i in saved if i not in self.sr_ip]
            try:
                super().trunk(role,start,width)
            finally:
                self.sites['SR']=saved
        else:
            super().trunk(role,start,width)

    def parcel(self,edge,start,cutoff):
        batch=super().parcel(edge,start,cutoff)
        if batch:
            c=self.ledger[self.role[edge[0]]]
            for _,_,chat,_,body in batch.items:
                key='sensor' if not chat else 'private' if body[0].topic in PRIVATE else 'admission' if body[0].topic=='admission' else 'group'
                c[key+'_legs']+=1
        return batch

    def tx(self,site,us,key):
        before=self.air[site]
        super().tx(site,us,key)
        c=self.ledger[self.role[site]]
        c[key+'_us']+=self.air[site]-before
        c[key+'_tx']+=1

    def record(self,u,lane,before,collision):
        super().record(u,lane,before,collision)
        us=self.stats['client_us']-before
        if us:
            assert u not in self.boundary
            c=self.ledger[self.role[self.home[u]]]
            c['ul_us']+=us
            c['ul']+=1
            c[lane]+=1
            c['collisions']+=int(collision)

    def collected(self,reading,site,now):
        if site in self.bridge.hubs and reading[0] in self.mobiles:
            self.c['mobile_core']+=1
            self.c['mobile_fresh']+=now-reading[1]<18*BEAT
        super().collected(reading,site,now)

    def accept_posts(self,u,posts,leased,now,width):
        for p in posts:
            if p.topic in PRIVATE:
                self.ledger[self.role[self.home[u]]]['private_ul']+=1
        super().accept_posts(u,posts,leased,now,width)


def count_results(m):
    c=m.c.copy()
    stats=m.stats
    c.update({k:stats[k] for k in ('samples','sensor_core','on_time','sensor_overwritten',
             'regional_wanted','weather_wanted','event_wanted','relay_chat_drop','relay_reading_drop',
             'source_overflow','parcel_loss','duplicate_parcels','pending_data')})
    for topic in ('regional','weather','event'):
        c[topic]=len(m.lat[topic])
    for p in m.posts:
        if p.topic not in PRIVATE:
            c['mobile_group_done']+=sum(u in m.mobiles for u in p.heard)
        elif p.born<m.stop*BEAT-HOUR:
            u=target(p)
            t=m.done.get(p.serial)
            ok=t is not None and t<p.expires
            for who,idx in (('rx',u),('tx',p.sender)):
                x=m.mobiles.get(idx)
                if not x:
                    continue
                near=any(-3*BEAT<=p.born-k*BEAT<3*BEAT for k in x.changes)
                if near:
                    c[who+'_near']+=1
                    c[who+'_done']+=ok
                    c[who+'_60']+=ok and t-p.born<=6*BEAT
                if who=='rx' and any(p.born<k*BEAT<min(t or p.expires,p.expires) for k in x.changes):
                    c['straddle']+=1
                    c['straddle_done']+=ok
            role=m.role[m.origin[p.sender]]
            m.ledger[role]['posted']+=1
            m.ledger[role]['heard']+=ok
            m.ledger[role]['heard60']+=ok and t-p.born<=6*BEAT
    for p in m.probes:
        if p.born<m.stop*BEAT-HOUR:
            t=m.done.get(p.serial)
            for label in ('probe','moved_probe' if p.trigger.switched else 'aborted_probe'):
                c[label]+=1
                c[label+'_done']+=bool(t and t<p.expires)
                c[label+'60']+=bool(t and t-p.born<=6*BEAT)
    for group in m.groups:
        first=group[0]
        if first.born>=(m.stop*BEAT-HOUR):
            continue
        visitor=first in m.visitor_posts
        pair=first.sender,target(first)
        scopes=['overall','visit' if visitor else 'ordinary']
        if any(u in m.mobiles for u in pair):
            scopes.append('mobile')
        else:
            scopes.append('fixed')
        sent=done=ten=minute=0
        for p in group:
            if p not in m.generated or p.born>=first.born+HOUR:
                break
            sent+=1
            t=m.done.get(p.serial)
            if not t or t>=first.born+HOUR:
                break
            done+=1
            ten+=t-p.born<=BEAT
            minute+=t-p.born<=6*BEAT
        for scope in scopes:
            c[scope+'_planned']+=6
            c[scope+'_sent']+=sent
            c[scope+'_done']+=done
            c[scope+'_10']+=ten
            c[scope+'_60']+=minute
            c[scope+'_complete']+=done==6
    c['served']=sum(m.first*BEAT<=t<m.stop*BEAT for t in m.done.values())
    c['peak_us']=m.peak
    c['mobile_clients']=len(m.mobiles)
    assert c['samples']==80*len(m.enrolled)
    assert c['mobile_samples']==80*len(m.mobiles)
    assert len(m.done)==len(m.lat['local'])+len(m.lat['routed'])
    assert c['mobile_group_done']<=c['mobile_group_wanted']
    assert all(x.generation==len(x.changes) for x in m.mobiles.values())
    assert all(m.home[u]==i for i,seats in enumerate(m.users) for u in seats)
    assert all(m.occupied[s]==sum(m.home[x.user]==s for x in group) for s,(_,group) in m.areas.items())
    audit(m)
    return c


def trial(case,mode,path,load,extra,seed,cap=112,pace=3):
    m=conv.scenario('dense','double',seed,simulation=Mobile)
    m.experiment(case,mode,path,load,extra,cap,pace)
    with patch.object(frame.packed,'grant_size',frame.grant):
        m.run().summary()
    return dict(case=case,mode=mode,path=path,load=load,extra=extra,seed=seed,cap=cap,pace=pace,
                counts=count_results(m),roles=m.ledger)


def aggregate(rows):
    """Pooled outcomes, per-network-hour costs and per-seed extremes."""
    f=rows[0]
    out={k:f[k] for k in ('case','mode','path','load','extra','cap','pace')}
    assert all(all(r[k]==v for k,v in out.items()) for r in rows)
    out['seeds']=' '.join(str(r['seed']) for r in rows)
    hours=out['network_hours']=4*len(rows)
    c=sum((Counter(r['counts']) for r in rows),Counter())
    for k in ('served','started','entries','returns','moves','aborts','rejected','reversals','wait_ticks',
              'polls','forwarded','forward_duplicate','stale_route','bitmap_hit','abandoned',
              'mobile_clients','viable','offload','stranded','samples','mobile_samples','sensor_overwritten',
              'regional_wanted','weather_wanted','event_wanted','mobile_group_wanted','source_overflow',
              'relay_chat_drop','relay_reading_drop','probe','moved_probe','aborted_probe','rx_near','tx_near','straddle'):
        out[k]=c[k]
    out.update(served_h=round(c['served']/hours,2),offload_pct=b.pct(c['offload'],c['viable']),
               stranded_pct=b.pct(c['stranded'],c['mobile_clients']*1440),
               wait_s=round(10*c['wait_ticks']/c['moves'],2) if c['moves'] else None,
               max_seats=max(96,max(r['counts'].get('max_seats',0) for r in rows)),
               peak_station_s=round(max(r['counts']['peak_us'] for r in rows)/b.SECOND,4))
    for name,base in [('sensor_core','samples'),('on_time','samples'),('mobile_core','mobile_samples'),
                      ('mobile_fresh','mobile_samples'),('mobile_group_done','mobile_group_wanted'),
                      ('regional','regional_wanted'),('weather','weather_wanted'),('event','event_wanted'),
                      ('straddle_done','straddle'),('rx_done','rx_near'),('rx_60','rx_near'),
                      ('tx_done','tx_near'),('tx_60','tx_near'),('probe_done','probe'),('probe60','probe'),
                      ('moved_probe_done','moved_probe'),('moved_probe60','moved_probe'),
                      ('aborted_probe_done','aborted_probe'),('aborted_probe60','aborted_probe')]:
        out[name]=c[name]
        out[name+'_pct']=b.pct(c[name],c[base])
    for scope in ('overall','ordinary','visit','mobile','fixed'):
        n=c[scope+'_planned']
        out[scope+'_planned']=n
        for key in ('sent','done','10','60','complete'):
            label=scope+'_'+key
            out[label]=c[label]
            out[label+'_pct']=b.pct(c[label]*(6 if key=='complete' else 1),n)
    for key in ('overall_10','visit_60','mobile_complete'):
        den=key.split('_')[0]+'_planned'
        values=[b.pct(r['counts'].get(key,0)*(6 if key.endswith('complete') else 1),
                      r['counts'][den]) for r in rows if r['counts'].get(den)]
        out[key+'_min_pct']=min(values,default=None)
        out[key+'_max_pct']=max(values,default=None)
    radio=0
    for role in ('MR','LR','SR'):
        prefix=role+'_'
        a=sum((Counter(r['roles'][role]) for r in rows),Counter())
        if role!='SR':
            out[prefix+'away_pct']=b.pct(c[prefix+'away'],c[prefix+'mobile_beats'])
        for k in ('ul','home_tx','shared','collisions','private_ul','down_tx','admission_legs',
                  'private_legs','sensor_legs','group_legs','posted','heard','heard60'):
            out[prefix+k]=a[k]
        tower=sum(a[k+'_us'] for k in ('down','grant','page','relay','mgmt'))
        client=a['ul_us']+a['home_us']
        radio+=tower+client
        for k,us in [('client',client),('tower',tower),('relay',a['relay_us']),
                     ('down',a['down_us']),('all',client+tower)]:
            out[prefix+k+'_s_h']=round(us/b.SECOND/hours,4)
    out['network_s_h']=round(radio/b.SECOND/hours,4)
    out['license']=sb.idle.LICENSE
    return out


def panel():
    for case in ('staggered','crowd'):
        for mode in MODES:
            if mode=='spread180':
                continue
            for extra in ((0,90,180,270,360) if mode in ('stay','resume','spread') else (0,)):
                extended=extra in (0,180) and (mode in ('stay','resume') or case=='crowd' and mode=='spread')
                yield case,mode,'hybrid','resident',extra,112,3,SEEDS if extended else SEEDS[:4]
    for case,mode,levels in [('staggered','extend',(180,270,360)),('crowd','spread180',(0,90,180,270,360))]:
        for extra in levels:
            yield case,mode,'hybrid','resident',extra,112,3,SEEDS[:4]
    for mode in ('cut','forward','resume','spread','extend','spread180'):
        yield 'crossing',mode,'hybrid','resident',0,112,3,SEEDS[:4]
    for mode in ('stay','resume'):
        for path in ('ip','radio'):
            for extra in (0,180):
                yield 'staggered',mode,path,'resident',extra,112,3,SEEDS[:4]
    for mode in ('stay','resume','spread'):
        for extra in (0,90):
            yield 'crowd',mode,'hybrid','busy',extra,112,3,SEEDS[:4]
    for extra in (0,180):
        yield 'crowd','spread','hybrid','resident',extra,120,3,SEEDS[:4]
    for case,modes,levels in [('staggered',('stay','resume'),(45,60,120,450,540)),
                              ('crowd',('stay','spread'),(45,60,120))]:
        for mode in modes:
            for extra in levels:
                yield case,mode,'hybrid','resident',extra,112,3,SEEDS[:4]


def execute(job):
    args,read,save=job
    name='-'.join(map(str,args))+'.json'
    if read:
        data=json.loads((read/name).read_text())
        if tuple(data[k] for k in ('case','mode','path','load','extra','seed','cap','pace'))!=args:
            raise ValueError('wrong input '+name)
        return data
    result=trial(*args)
    if save:
        with (save/name).open('x') as stream:
            json.dump(result,stream)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--study',action='store_true')
    p.add_argument('--case',choices=CASES,default='staggered')
    p.add_argument('--modes',choices=MODES,nargs='+',default=['stay','resume','spread'])
    p.add_argument('--path',choices=PATHS,default='hybrid',help='SR connections only')
    p.add_argument('--load',choices=LOADS,default='resident')
    p.add_argument('--extra',type=int,nargs='+',default=[180],help='additional planned posts per branch-hour')
    p.add_argument('--cap',type=int,default=112,help='SR occupants including 96 residents')
    p.add_argument('--pace',type=int,default=3,help='beats between offers for an SR seat')
    p.add_argument('--seeds',type=int,nargs='+',default=SEEDS[:4])
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--per-seed',action='store_true')
    paths=p.add_mutually_exclusive_group()
    paths.add_argument('--read',type=Path)
    paths.add_argument('--save',type=Path)
    a=p.parse_args()
    if not 96<=a.cap<=128 or min(a.pace,a.workers)<1:
        p.error('use a seat cap of 96..128 and positive pace and worker count')
    if any(x<0 or x%3 for x in a.extra):
        p.error('extra traffic must be a nonnegative multiple of three')
    cases=list(panel()) if a.study else [(a.case,m,a.path,a.load,x,a.cap,a.pace,a.seeds)
                                         for x in a.extra for m in a.modes]
    jobs=[((c,m,path,load,x,s,cap,pace),a.read,a.save)
          for c,m,path,load,x,cap,pace,seeds in cases for s in seeds]
    if len(set(jobs))!=len(jobs):
        p.error('duplicate jobs')
    if a.save:
        a.save.mkdir(parents=True,exist_ok=True)
    if a.workers==1:
        rows=list(map(execute,jobs))
    else:
        from multiprocessing import Pool
        with Pool(a.workers) as pool:
            rows=pool.map(execute,jobs,chunksize=1)
    if a.per_seed:
        sb.idle.write(aggregate([r]) for r in rows)
    else:
        it=iter(rows)
        sb.idle.write(aggregate([next(it) for _ in seeds]) for *_,seeds in cases)


if __name__=='__main__':
    main()
