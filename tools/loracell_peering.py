#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Isolated two-operator experiment. Existing schedules and v1 stay unchanged."""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass, replace
import hashlib
from multiprocessing import Pool
import random
import sys
from unittest.mock import patch

import loracell_recovery as rec
from loracell_recovery import START, END, H, S, d, shared, lc, t, GRAPHS

B=t.B
# Prefixes are fixture labels for two independently administered networks.
HOST, HOME=17,34
SITES=tuple(i for i in range(8,24) if t.PARENT[i]!=3)
SEEDS=rec.MATCHED


def network(site):
    return HOME if t.PARENT[site]==3 else HOST


def address(prefix,client,wide=False):
    """Field form is known from context. A local 15-bit ID has no prefix."""
    bits=14 if wide else 15
    if not 1<=client<1<<bits:
        raise ValueError("home client out of range")
    if prefix is None:
        return client.to_bytes(2,'big')
    if not 0<=prefix<1<<(24-bits):
        raise ValueError("prefix out of range")
    return (prefix<<bits | client).to_bytes(3,'big')


def identify(raw,local,wide=False):
    bits=14 if wide else 15
    value=int.from_bytes(raw,'big')
    if len(raw)==2:
        address(None,value,wide)
        address(local,value,wide)
        return local,value
    if len(raw)!=3:
        raise ValueError("bad identity length")
    p,u=divmod(value,1<<bits)
    address(p,u,wide)
    return p,u


@dataclass(frozen=True)
class Policy:
    seats:int=0
    groups:tuple=()
    sensors:int=0
    offered:int=16
    dialogs:int=2
    local_sink:bool=False

    def __post_init__(self):
        if not 0<=self.sensors<=self.seats<=self.offered<=16:
            raise ValueError("SR visitor budget")

    def allows(self,peer,service,rank,group=None):
        if peer!=HOME or not 0<=rank<self.seats:
            return False
        return (service in ('dm','receipt') or
                service=='group' and group in self.groups or
                service=='sensor' and rank<self.sensors)


POLICIES={'closed':Policy(), 'one':Policy(1), 'four':Policy(4),
          'select':Policy(4,('regional',),1),
          'collector':Policy(4,('regional',),1,local_sink=True), 'eight':Policy(8),
          'full':Policy(16), 'bulk':Policy(16,('regional',),16)}


class Border(shared.Ledger):
    def send(self,i,radio,up,now,width,sf,ends=None):
        x,y=self.edges[i]
        before=self.c['up_us']+self.c['hub_us']
        super().send(i,radio,up,now,width,sf,ends)
        if network(x)!=network(y):
            self.c['border_us']+=self.c['up_us']+self.c['hub_us']-before

    def deliver(self,item,up,i,now):
        x,y=self.edges[i]
        if network(x)!=network(y):
            _,kind,_,targets,body=item
            assert all(network(dst)==network(y if up else x) for dst in targets)
            if kind==t.tr.SENSOR:
                assert isinstance(body,tuple) and body[0] in self.m.reporting
            elif kind==t.tr.GROUP:
                assert body in self.m.remote_groups
            else:
                assert kind in (t.tr.DATA,t.tr.RECEIPT)
                assert body.sender in self.m.guests or next(iter(body.targets.values()))[0] in self.m.guests
            self.c['crossed']+=1
        return super().deliver(item,up,i,now)


class Region(rec.Recovery):
    recovery_config=rec.POLICIES['mask']
    pact=Policy()

    def install(self):
        super().install()
        self.residents=self.enrolled.copy()
        self.pairings=[]
        self.guests={}
        self.sharing=set()
        self.reporting=set()
        self.remote_groups=set()
        self.resident_groups={}
        self.guest_bindings={}
        # Keep locally generated offers. Re-pair a remote resident DM with a
        # resident of its own network. Keep urgency and reply order unchanged.
        rng=random.Random(self.a.seed+82299)
        def partner(u):
            i=self.home[u]
            choices=[j for j in t.PARENT if j!=i and network(j)==network(i)]
            return rng.choice(self.talkers[rng.choice(choices)])
        for posts in self.groups:
            u=posts[0].sender
            v=next(iter(posts[0].targets.values()))[0]
            if network(self.home[u])!=network(self.home[v]):
                v=partner(u)
                for p in posts:
                    p.sender=u
                    p.targets={self.home[v]:(v,)}
                    u,v=v,u
        for batch in self.traffic.values():
            for p in batch:
                if p in self.urgent_posts and network(self.home[p.sender])!=network(next(iter(p.targets))):
                    v=partner(p.sender)
                    p.targets={self.home[v]:(v,)}
        # The home service reserves return seats for these visitors. They
        # occupy previously empty host SR positions, never fixed town ranks.
        for i in SITES:
            empty=sorted(set(self.users[i])-self.residents)
            random.Random(self.a.seed*101+i).shuffle(empty)
            for rank,u in enumerate(empty[:self.pact.seats]):
                assert self.pact.allows(HOME,'dm',rank)
                self.guests[u]=rank
                self.guest_bindings[u]=address(HOME,1024+16*SITES.index(i)+rank)
                if self.pact.allows(HOME,'sensor',rank):
                    self.reporting.add(u)
                    self.enrolled.add(u)  # Enables periodic sampling only.
                if rank%4==0 and self.pact.allows(HOME,'group',rank,'regional'):
                    self.sharing.add(u)
                    self.live.add(u)
                    self.always.add(u)
                else:
                    self.clients.add(u)
                    self.by_role['SR'].add(u)
                    self.poll[self.phase[u]].add(u)
                    self.buckets[i,self.phase[u],self.bucket[u]].add(u)
                if self.radio.tier[u]=='weak':
                    self.weak.append(u)
        assert len(set(self.guest_bindings.values()))==len(self.guests)
        # Region-wide chat is local by origin. Weather originates on host 0.
        # Only the selected home channel reaches explicitly joined guests.
        for p in self.group_offer:
            src=network(self.home[p.sender]) if p.sender>=0 else HOST
            p.targets={i:users for i,users in p.targets.items() if network(i)==src}
            if p.topic=='regional':
                self.resident_groups[p]=set().union(*p.targets.values())-{p.sender}
                if src==HOME and self.sharing:
                    self.remote_groups.add(p)
                    for i in SITES:
                        users=tuple(sorted(u for u in self.sharing if self.home[u]==i))
                        if users:
                            p.targets[i]=users
        # Same visitors, correspondents and offered conversation clocks across
        # nested caps. Alternate who initiates. Replies require real reception.
        peers=sorted(u for u in self.residents if network(self.home[u])==HOME)
        for u in sorted(self.guests):
            rng=random.Random(self.a.seed*100000+u)
            for hour in range(17,21):
                for j in range(self.pact.dialogs):
                    v=rng.choice(peers)
                    x,y=(u,v) if j%2==0 else (v,u)
                    now=hour*H+rng.randrange(H)
                    posts=[]
                    for k in range(6):
                        p=t.b.Post(now,x,'routed',{self.home[y]:(y,)},0,now+H)
                        if k:
                            self.replies[posts[-1]]=p,delay
                        posts.append(p)
                        delay=rng.randint(5,90)*S
                        now+=delay
                        x,y=y,x
                    self.traffic[posts[0].born//B].append(posts[0])
                    self.pairings.append(posts)

    def listen_peer(self,p,i,*args):
        # The old neighboring alarm listener has no implicit cross-operator right.
        if network(i)==network(self.partner[i]):
            super().listen_peer(p,i,*args)

    def collected(self,reading,site,now):
        u,born=reading
        if u in self.guests:
            assert u in self.reporting and self.pact.allows(HOME,'sensor',self.guests[u])
            sink=t.PARENT[site] if self.pact.local_sink else 3
            self.router.forward(site,now,t.tr.SENSOR,now+180*S,(sink,),reading)
        else:
            super().collected(reading,site,now)

    def route(self,p,site,targets,now):
        # Only a direct bilateral route is installed. A lookup and existing
        # authenticated session provide a mapped handle for ordinary traffic.
        if p.topic in lc.sb.PRIVATE:
            v=next(iter(p.targets.values()))[0]
            if network(site)!=network(self.home[v]):
                guest=p.sender if p.sender in self.guests else v
                assert guest in self.guests
                assert self.pact.allows(HOME,'receipt' if p in self.originals else 'dm',self.guests[guest])
        if p.topic in t.b.TOPICS and any(network(i)!=network(site) for i in targets):
            assert p in self.remote_groups
            assert all(set(p.targets[i])<=self.sharing for i in targets if network(i)!=network(site))
        super().route(p,site,targets,now)


def score(m):
    c=Counter()
    trace=hashlib.sha256()
    for label,dialogs in [('resident',m.groups),('guest',m.pairings)]:
        for posts in dialogs:
            start=posts[0].born
            if not START<=start<END:
                continue
            if label=='resident':
                trace.update(str((start,posts[0].sender,posts[0].targets,
                                  tuple(m.replies[p][1] for p in posts[:-1]))).encode())
            close=start+H
            c[label+'_planned']+=6
            confirmed=0
            for p in posts:
                if p not in m.generated or p.born>=close:
                    continue
                arrival=m.done.get(p.serial,close)
                c[label+'_sent']+=1
                if arrival>=close:
                    continue
                c[label+'_delivered']+=1
                c[label+'_10']+=arrival-p.born<=10*S
                c[label+'_60']+=arrival-p.born<=60*S
                ack=m.receipts[p]
                confirmed+=m.done.get(ack.serial,close)<close
            c[label+'_verified']+=confirmed
            c[label+'_complete']+=confirmed==6
    for p,subscribers in m.resident_groups.items():
        if START<=p.born<END:
            c['listeners']+=len(subscribers)
            c['heard']+=len(p.heard&subscribers)
            if p in m.remote_groups:
                c['imports']+=1
                c['subscribers']+=len(m.sharing)
                c['received']+=len(p.heard&m.sharing)
                c['branches']+=sum(i in SITES for i in p.targets)
                c['arrived']+=sum(i in SITES for i in p.arrived)
    for u,born in m.issued:
        if START<=born<END:
            tag='remote' if u in m.guests else 'native'
            c[tag+'_samples']+=1
            c[tag+'_landed']+=(u,born) in m.landed
    c['alarms']=sum(START<=p.born<END for p in m.alarms)
    c['alarms_done']=sum(START<=p.born<END and m.alarm_done.get(p,p.expires)<p.expires for p in m.alarms)
    c['border_ms']=round(m.router.c['border_us']/1000)
    c['crossed']=m.router.c['crossed']
    assert m.guests or c['crossed']==0
    c['tower_ms']=round(sum(m.air_by_board.values())/1000)
    c['backhaul_ms']=round(m.stats['relay_us']/1000)
    c['peak_ms']=round(m.peak/1000)
    assert c['native_samples']==416*40 and c['remote_samples']==40*len(m.reporting)
    assert c['guest_planned']==len(m.guests)*12*m.pact.dialogs
    assert c['received']<=c['subscribers'] and c['arrived']<=c['branches']
    return c,trace.hexdigest()


FIELDS=[tag+'_'+field for tag in ('resident','guest') for field in
        ('planned','sent','delivered','10','60','verified','complete')]
FIELDS+='listeners heard imports subscribers received branches arrived native_samples native_landed remote_samples remote_landed alarms alarms_done tower_ms backhaul_ms border_ms crossed peak_ms'.split()


def run(args):
    name,graph,plan,level,seed=args
    spec=replace(shared.PLANS[plan],gather=True)
    with patch.object(shared,'Ledger',Border),patch.object(Region,'pact',POLICIES[name]),patch.object(shared,'Packed',Region), \
         patch.dict(shared.PLANS,{plan:spec}),patch.object(rec.Queue,'next_packet',rec.pack), \
         patch.dict(t.LOADS,rec.dl.LEVELS),patch.object(lc.load,'demand',d.demand):
        m=shared.run_model(plan,graph,level,seed)
        c,sig=score(m)
        return dict(policy=name,graph=graph,radios=m.test.boards,load=level,seed=seed,
                    applicants=len(SITES)*m.pact.offered,admitted=len(m.guests),hours=2,
                    **{k:c[k] for k in FIELDS},trace=sig,license='CC BY 4.0, Jonathan Yantis')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seeds',nargs='+',type=int,default=SEEDS)
    p.add_argument('--plans',nargs='+',choices=('range','range4'),default=['range','range4'])
    p.add_argument('--levels',nargs='+',choices=rec.LEVELS,default=['plus'])
    p.add_argument('--policies',nargs='+',choices=POLICIES,default=list(POLICIES))
    p.add_argument('--graphs',nargs='+',choices=GRAPHS,default=GRAPHS)
    p.add_argument('--workers',type=int,default=1)
    a=p.parse_args()
    if not __debug__ or len(set(a.seeds))!=len(a.seeds):
        p.error('Use assertions and distinct seeds')
    cases=[(name,g,plan,l,s) for s in a.seeds for g in a.graphs for plan in a.plans
           for l in a.levels for name in a.policies]
    traces={}
    writer=None
    with Pool(a.workers,maxtasksperchild=4) as pool:
        for row in pool.imap(run,cases):
            key=(row['seed'],row['load'])
            assert traces.setdefault(key,row['trace'])==row['trace']
            if writer is None:
                writer=csv.DictWriter(sys.stdout,fieldnames=list(row),lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)


if __name__=='__main__':
    main()
