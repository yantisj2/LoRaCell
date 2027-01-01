#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Short priority events inside the LoRaCell 2G spare-service study."""
from collections import Counter, defaultdict
from functools import partial
import random
from unittest.mock import patch

from loracell_spare import Spare, B, S, START, END, HOUR, b, sb, lc, measure

tr=lc.trunk
MODES=('fifo','queue','protect','watch','paired','placed-fifo','placed','strict','placed-strict',
       'full','placed-full','economy','placed-economy')


def priority_grant(role,history,winners,packed_ids):
    # One extra byte covers a four-position vacancy mask and two custody
    # bits (or a single four-bit index, enable bit and custody bit).
    base,cap=(109,152) if role=='SR' else (101,111)
    for depth in range(4,0,-1):
        n=winners+sum(list(history)[-depth:])
        size=base+lc.frame.qk_policy.selector_bytes(role,n,packed_ids)
        if size<=cap:
            return size,depth
    raise ValueError('priority grant overflow')


class Queue(tr.Pipe):
    """Allow one expedited item per new parcel. Retries still go first."""
    def __init__(self,urgent):
        super().__init__()
        self.urgent=urgent
        self.fast=[]

    def put(self,item,c):
        if self.urgent(item[-1]) and self.n<256 and len(self.fast)<8:
            self.fast.append(item)
            self.n+=1
            self.peak=max(self.peak,self.n)
        else:
            super().put(item,c)

    def next_packet(self,now,cut,c):
        if not self.fast:
            return super().next_packet(now,cut,c)
        for item in self.fast.copy():
            if item[2]<=now:
                self.fast.remove(item)
                self.n-=1
                c[tr.NAMES[item[1]]+'_expired']+=1
        eligible=next((item for item in self.fast if item[0]<=cut),None)
        link=self.custody
        if not eligible or link.due(cut) or (link.pending and link.seq-min(link.pending)>=8):
            return super().next_packet(now,cut,c)
        self.fast.remove(eligible)
        self.n-=1
        items=[eligible]
        size=52+tr.COST[eligible[1]]
        while True:
            choices=[]
            for k,q in enumerate(self.queue):
                while q and q[0][2]<=now:
                    q.popleft()
                    self.n-=1
                    c[tr.NAMES[k]+'_expired']+=1
                if q and q[0][0]<=cut and size+tr.COST[k]<=216:
                    choices.append((k==tr.SENSOR,q[0][0],k))
            if not choices:
                break
            k=min(choices)[2]
            items.append(self.queue[k].popleft())
            size+=tr.COST[k]
            self.n-=1
        return link.insert(items,size,now)


class Router(lc.Router):
    def __init__(self,m):
        super().__init__(m)
        if m.expedite:
            self.up=[Queue(m.urgent) for _ in self.edges]
            self.down=[Queue(m.urgent) for _ in self.edges]
            for e,(x,y) in enumerate(self.edges):
                self.routes[x,y],self.routes[y,x]=self.up[e],self.down[e]

    def forward(self,site,t,kind,expiry,targets,body):
        if body in self.m.alarms and site in targets:
            assert len(targets)==1 and kind==tr.SENSOR
            if t<min(expiry,self.end):
                assert body not in self.m.alarm_done
                self.m.alarm_done[body]=t
            return
        super().forward(site,t,kind,expiry,targets,body)


class Priority(Spare):
    def events_setup(self,mode,episodes):
        self.expedite=mode not in ('fifo','placed-fifo')
        self.full_size=mode in ('full','placed-full','economy','placed-economy')
        self.strict=self.full_size or mode in ('strict','placed-strict')
        self.paired=self.strict or mode in ('paired','placed')
        self.held_alerts={}
        self.failed_alerts=[]
        self.protect=self.paired or mode in ('protect','watch')
        self.alarms=set()
        self.urgent_posts=set()
        self.alarm_done={}
        self.reserved=defaultdict(set)
        self.fast_count=Counter()
        self.active_mode=mode
        self.router=Router(self)
        rng=random.Random(self.a.seed+82808)
        placement=random.Random(self.a.seed+17916)
        self.authorized={}
        for i,seats in enumerate(self.users):
            users=[u for u in seats if u in self.enrolled]
            pair=self.authorized[i]=rng.sample(users,2)
            if mode.startswith('placed'):
                # A different deployment population. No change to path power.
                for idx,u in enumerate(pair):
                    if self.radio.estimate[u]<6:
                        self.usage['reassigned']+=1
                        pair[idx]=placement.choice([v for v in users if v not in pair
                                                   and self.radio.estimate[v]>=6])
            if self.paired or mode=='watch':
                self.always.update(self.authorized[i])
        for h in range(4):
            for event in range(episodes):
                # Same three-second regional event for every cell. Each client
                # originates at most one urgent object per episode.
                period=HOUR//episodes
                at=(17+h)*HOUR+event*period+rng.randrange(5*S,period-5*S)
                for i,pair in self.authorized.items():
                    x,y=pair[::1 if event%2 else -1]
                    t=at+rng.randrange(3*S)
                    sensor=b.Post(t,x,'alarm',{},0,t+180*S)
                    self.alarms.add(sensor)
                    self.traffic[t//B].append(sensor)
                    remote=(i+event)%2
                    dest=rng.choice([j for j in self.authorized if j!=i]) if remote else i
                    u=rng.choice(self.authorized[dest]) if remote else x
                    t=at+rng.randrange(3*S)
                    p=b.Post(t,y,'routed' if remote else 'local',{dest:(u,)},0,t+HOUR)
                    self.urgent_posts.add(p)
                    self.traffic[t//B].append(p)
        return self

    def urgent(self,p):
        return p in self.alarms or p in self.urgent_posts or self.originals.get(p) in self.urgent_posts

    def priority_copy(self,d):
        return self.protect and self.urgent(d.post)

    def keep(self,d,t,center,offsets):
        if (self.active_mode.endswith('economy') and self.priority_copy(d)
                and d.post in self.originals):
            # Limit blind echoes for which there is no positive feedback.
            offsets=(1,10,45) if self.radio.estimate[sb.target(d)]<6 else (1,)
        super().keep(d,t,center,offsets)

    def route(self,p,site,targets,now):
        if p in self.alarms:
            self.ups[p]=now
            self.router.forward(site,now,tr.SENSOR,p.expires,(self.router.parent[site],),p)
            return
        super().route(p,site,targets,now)

    def prepare(self,beat):
        self.fast_count.clear()
        self.vacant=defaultdict(dict)
        assert not self.held_alerts
        for p in self.failed_alerts:
            if p.expires>self.tick*B:
                self.retry_receipt(p)
        self.failed_alerts.clear()
        if self.protect:
            for i,pair in self.authorized.items():
                role=self.cells[i]['role']
                n=self.limits[i]
                # The tower cannot tell which transmissions succeeded. Every
                # prior data position must stay reserved even on a lost frame.
                free=[p for p in reversed(range(n)) if p not in self.reserved[i]
                      and (not self.paired or p>=n-4)]
                for j,pos in enumerate(free[:2 if self.paired else 1]):
                    self.vacant[role,pos][i]=pair[(self.tick+j)%2]
        self.reserved.clear()
        if self.expedite:
            for pair in self.authorized.values():
                for u in pair:
                    fifo=self.source[u]
                    if len(fifo)>1:
                        urgent=[p for p in fifo if self.urgent(p) and p.born<=self.tick*B<p.expires]
                        for p in reversed(urgent):
                            fifo.remove(p)
                            fifo.appendleft(p)
        super().prepare(beat)
        if self.strict:
            # Freeze the special upload at the grant. Its success/failure
            # cannot affect ordinary access during this beat.
            for sites in self.vacant.values():
                for u in sites.values():
                    fifo=self.source[u]
                    p=next((q for q in fifo if q.born<=self.tick*B<q.expires and
                            (q in self.alarms or q in self.urgent_posts)),None)
                    if p is not None and self.hears(u):
                        fifo.remove(p)
                        self.held_alerts[u]=p

    def trunk(self,role,start,width):
        if self.protect and role[0]=='return':
            r,j=role[1:]
            for i,u in self.vacant[r,j].items():
                assert i not in self.turns_now.get((r,j),{})
                fifo=self.source[u]
                if self.strict:
                    p=self.held_alerts.pop(u,None)
                else:
                    p=next((q for q in fifo if q.born<=start<q.expires and
                            (q in self.alarms or q in self.urgent_posts)),None)
                if p is None or p.expires<=start or not self.hears(u):
                    continue
                assert u in self.authorized[i]
                self.audit(u)
                # A different, explicitly granted profile only in an unused
                # position. Same width and guard, both original tags retained.
                sf=lc.RETURN_SF[r]-int(self.full_size)
                cost=tr.rf(sf,64 if self.full_size else 48)
                assert cost+30000<=width and cost<=400000
                before=self.stats['client_us']
                self.stats['client_us']+=cost
                self.sent.add(u)
                self.usage['priority_attempts']+=1
                if self.ul_ok(u,sf):
                    self.usage['priority_hits']+=1
                    if not self.strict:
                        fifo.remove(p)
                    self.accept_posts(u,[p],False,start,width)
                else:
                    self.stats['uplink_loss']+=1
                    if self.strict:
                        self.failed_alerts.append(p)
                self.record(u,'scheduled',before,False)
        super().trunk(role,start,width)

    def enqueue_dl(self,d,due,priority):
        if self.expedite and self.urgent(d.post):
            if priority==0:
                priority=-2
            elif self.protect and getattr(d,'optional',False):
                if not self.valid(d,due):
                    self.books[d.site].pop(d.post,None)
                    return
                priority=-1
        super().enqueue_dl(d,due,priority)

    def down_ready(self,d,now):
        if self.priority_copy(d) and getattr(d,'optional',False):
            if self.fast_count[d.site] or any(self.urgent(p) for p in self.chosen):
                return False
        return super().down_ready(d,now)

    def receive_down(self,d,pri,t,*args):
        if d.post.topic in sb.PRIVATE and d.post not in self.originals:
            self.reserved[d.site].add(self.position)
        if pri==-1:
            self.fast_count[d.site]+=1
            self.usage['priority_repeats']+=1
            pri=3
        super().receive_down(d,0 if pri==-2 else pri,t,*args)


def score(m):
    c=measure(m)
    for p in m.alarms|m.urgent_posts:
        if not START<=p.born<END:
            continue
        assert p in m.generated and p.sender in m.authorized[m.home[p.sender]]
        end=p.expires
        up=m.ups.get(p,end)
        if p in m.alarms:
            labels=['alarm']
            arrived=m.alarm_done.get(p,end)
            assert p not in m.receipts
        else:
            labels=['urgent',p.topic+'_urgent']
            arrived=m.done.get(p.serial,end)
            ack=m.receipts.get(p)
            verified=m.done.get(ack.serial,end) if ack else end
            if verified<end:
                assert arrived<verified and ack.heard=={p.sender}
            if arrived<end:
                assert ack and up<=p.at_cell<arrived
        if m.cells[m.home[p.sender]]['role']=='SR':
            labels.append('hot_'+labels[0])
        if m.radio.tier[p.sender]=='weak':
            labels.append('edge_'+labels[0])
        for k in labels:
            c[k+'_n']+=1
            c[k+'_up']+=up<end
            c[k+'_done']+=arrived<end
            for sec in (10,30,60,180):
                c[k+'_'+str(sec)]+=arrived<end and arrived-p.born<=sec*S
            if p in m.urgent_posts:
                c[k+'_verified']+=verified<end
                c[k+'_verified60']+=verified<end and verified-p.born<=60*S
    return c


def simulate(a,seed,service,episodes):
    m=lc.conv.scenario('dense','double',seed,simulation=Priority).scenario(a.case())
    m.setup_spare(a).events_setup(service,episodes)
    grant=priority_grant if m.protect else partial(lc.grant_with_returns,extended=True)
    with patch.object(lc.frame.packed,'grant_size',grant):
        m.run().summary()
    lc.audit(m)
    assert len(m.landed)==m.stats['sensor_core']
    assert m.stats['samples']==len(m.issued)==len(m.enrolled)*80
    assert not any(p in m.receipts for p in m.alarms)
    return score(m)
