#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Admission-only sensitivity for a border SR site. No active hardware or credentials."""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from math import ceil
import random
import sys

from loracell_peering import address, identify, t

# The model starts after discovery. A client has stopped use of its old
# context before attempting a new admission. The home service fences it.
BEATS=180
HOST=511
CELL=19
LEASE=180
PENDING=18
R=t.tr.rf


@dataclass(frozen=True)
class Binding:
    identity:bytes
    cell:int
    alias:int
    generation:int
    expires:int


class Directory:
    """Reference semantics only. The home owns generation, the host owns slots."""
    def __init__(self,peers,cap,*,wide=False):
        self.peers=frozenset(peers)
        self.wide=wide
        if (not 0<=cap<=16 or len(self.peers)>512 or HOST in self.peers or
                not self.peers<=set(range(1024 if wide else 512))):
            raise ValueError('Invalid roster')
        self.cap=cap
        self.generation={}
        self.seats={}
        self.active=set()

    def bind(self,key,now,expected,*,home_ok,verified,old_stopped):
        prefix,_=identify(key,HOST,self.wide)
        if (len(key)!=3 or prefix not in self.peers or not home_ok or not verified or
                not old_stopped or self.generation.get(key,0)!=expected or expected>=0xffffffff):
            return None
        used={b.alias for k,b in self.seats.items() if k!=key and b.expires>now}
        alias=next((a for a in range(96,96+self.cap) if a not in used),None)
        if alias is None:
            return None
        self.generation[key]=expected+1
        binding=Binding(key,CELL,alias,expected+1,now+LEASE)
        self.active.discard(key)
        self.seats[key]=binding
        return binding

    def current_binding(self,b,now,*,current,pps,route):
        return (b is not None and current and pps and route and
                identify(b.identity,HOST,self.wide)[0] in self.peers and b.expires>now and
                self.seats.get(b.identity)==b and self.generation[b.identity]==b.generation)

    def activate(self,b,now,*,confirmed,**checks):
        if not confirmed or not self.current_binding(b,now,**checks):
            return False
        self.active.add(b.identity)
        return True

    def valid(self,b,now,**checks):
        return self.current_binding(b,now,**checks) and b.identity in self.active

    def revoke(self,prefix):
        self.peers=self.peers-{prefix}
        for key in list(self.seats):
            if identify(key,HOST,self.wide)[0]==prefix:
                self.withdraw(key)

    def withdraw(self,key):
        self.active.discard(key)
        self.seats.pop(key,None)


@dataclass
class Entry:
    key:bytes
    peer:int
    step:str='waiting'
    due:int=0
    deadline:int=0
    binding:Binding=None


def trial(seed,arrivals,active,cap,case,timeout=PENDING,initial=1):
    # Rotate one up/down pair over physically scheduled direct neighbors.
    # Configured but unused agreements never occupy a turn or create a route.
    rng=random.Random(seed)
    directory=Directory(range(active),cap)
    users=[Entry(address(j%active,1+j//active),j%active) for j in range(arrivals)]
    rng.shuffle(users)
    c=Counter()
    def attempt(sf,size,loss,side):
        us=R(sf,size)
        assert us<=400000
        c[side+'_us']+=us
        return rng.random()>=loss
    def gate_open(tick):
        return not (case=='cut' and 36<=tick<66) and case!='closed'
    def lane(u,step,now):
        return u.step==step and u.due<=now
    pace=0
    probability=1/initial
    empty=0
    successes=[]
    for tick in range(BEATS):
        online=gate_open(tick)
        for u in users:
            if u.step not in ('waiting','active') and tick>=u.deadline:
                c['timeouts']+=1
                directory.withdraw(u.key)
                u.step='waiting'
                u.due=tick+rng.randint(2,6)
        if not online:
            # A lost boundary closes the hold, including in-flight reservations.
            for u in users:
                if u.step!='waiting':
                    c['withdrawn']+=u.step=='active'
                    directory.withdraw(u.key)
                    u.step='waiting'
                    u.due=tick+1
            continue
        # One local completion leg per beat. A final current signed grant
        # and valid admission are required before application transmission.
        ready=[u for u in users if u.step in ('offer','confirm','grant') and u.due<=tick]
        if ready:
            u=min(ready,key=lambda u:u.deadline)
            if u.step=='offer':
                if attempt(8,64,.06,'tower'):
                    u.step='confirm'
            elif u.step=='confirm':
                if attempt(8,32,.10,'client'):
                    u.step='grant'
            elif directory.activate(u.binding,tick,confirmed=True,current=rng.random()>=.05,pps=True,route=online):
                u.step='active'
                successes.append(10*(tick+1))
                c['activated']+=1
            u.due=tick+1
        reserved=sum(u.step!='waiting' for u in users)
        assert reserved<=cap
        # Adaptive tickets share one offered request position. The 49th
        # byte on the extended identity costs no extra SF8 symbols.
        if tick>=pace and reserved<cap:
            willing=[u for u in users if lane(u,'waiting',tick)]
            attempts=[u for u in willing if rng.random()>=.05 and rng.random()<probability]
            c['windows']+=1
            c['requests']+=len(attempts)
            c['client_us']+=len(attempts)*R(8,49)
            if len(attempts)>1:
                probability=max(1/32,probability/2)
                c['collided']+=len(attempts)
                empty=0
            elif not attempts:
                empty+=1
                if empty>=2:
                    probability=min(1,2*probability)
                    empty=0
            else:
                empty=0
                if rng.random()>=.10:
                    u=attempts[0]
                    u.step='intent'
                    u.deadline=tick+timeout
                    pace=tick+3
            for u in attempts:
                u.due=tick+rng.randint(1,5) if u.step=='waiting' else tick+1
        # Each successful transfer takes effect at the next beat. Control
        # requests and replies retain their identity across lost attempts.
        peer=tick%active
        for leg in ('intent','answer'):
            batch=sorted((u for u in users if u.peer==peer and lane(u,leg,tick)),
                         key=lambda u:u.deadline)[:4]
            if not batch:
                continue
            c['parcels']+=1
            if not attempt(9,24+48*len(batch),.03,'border'):
                continue
            for u in batch:
                if leg=='intent':
                    u.binding=directory.bind(u.key,tick,directory.generation.get(u.key,0),
                                             home_ok=True,verified=True,old_stopped=True)
                    assert u.binding
                    u.step='answer'
                else:
                    u.step='offer'
                u.due=tick+1
        c['peak']=max(c['peak'],sum(u.step!='waiting' for u in users))
        assert c['peak']<=cap
    active_users=[u for u in users if u.step=='active']
    assert len({u.binding.alias for u in active_users})==len(active_users)<=cap
    assert all(directory.valid(u.binding,BEATS-1,current=True,pps=True,route=True) for u in active_users)
    c['admitted']=len(active_users)
    c['pending']=sum(u.step not in ('waiting','active') for u in users)
    assert c['activated']-c['withdrawn']==c['admitted']
    return c,successes


def study(seeds=128):
    for case in ('closed','healthy','cut','paced','long'):
        timeout=48 if case=='long' else PENDING
        initial=32 if case in ('paced','long') else 1
        if case=='long':
            grid=[(36,8,16),(36,16,16)]
        elif case=='paced':
            grid=[(4,1,4),(36,1,4),(36,1,16),(36,4,16),(36,8,16),(36,16,16)]
        else:
            grid=([(36,1,4)] if case!='healthy' else
               [(4,1,4),(36,1,4),(36,1,16),(36,4,16),(36,8,16),(36,16,16)])
        for arrivals,active,cap in grid:
            c=Counter()
            waits=[]
            for seed in range(1000,1000+seeds):
                counts,delays=trial(seed,arrivals,active,cap,case,timeout,initial)
                c.update(counts)
                waits.extend(delays)
            waits.sort()
            yield dict(case=case,visitors=arrivals,scheduled_peers=active,cap=cap,trials=seeds,
                       timeout_s=timeout*10,initial_divisor=initial,
                       attempts=c['requests'],collided=c['collided'],activated=c['activated'],
                       withdrawn=c['withdrawn'],admitted=c['admitted'],remaining_pending=c['pending'],
                       waiting=arrivals*seeds-c['admitted']-c['pending'],timeouts=c['timeouts'],
                       p50_s=waits[ceil(.50*len(waits))-1] if waits else '',
                       p95_s=waits[ceil(.95*len(waits))-1] if waits else '',
                       client_us=c['client_us'],tower_us=c['tower_us'],border_us=c['border_us'],
                       license='CC BY 4.0, Jonathan Yantis')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seeds',type=int,default=128)
    a=parser.parse_args()
    if not __debug__ or a.seeds<1:
        parser.error('Enable assertions and use a positive number of seeds')
    rows=list(study(a.seeds))
    writer=csv.DictWriter(sys.stdout,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
