#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original datasets CC BY 4.0.
"""Two existing legacy gateway radios sharing one site LAN. No native users."""
import argparse
from collections import Counter,defaultdict
from heapq import heappop
import sys
from dataclasses import replace

from loracell_gateway import Gateway, Service, Contact, Pair
from loracell_gateway_sim import (S,H,FIRST,STOP,SEEDS,LOADS,HOME,USERS,Edge,
                                  bytes_on_air,workload,write)

CHANNELS=('ridge-mc','ridge-mt')


class PeerRadio(Edge):
    def __init__(self,mode,seed,plan):
        super().__init__(mode,seed,plan)
        self.side='mc' if mode=='us' else 'mt'
        self.channel=CHANNELS[self.side=='mt']
        self.aliases={u:(u+(256 if self.side=='mt' else 0)).to_bytes(32,'big') for u in USERS}
        contacts=[Contact(k,u,frozenset()) for u,k in self.aliases.items()]
        self.gw=Gateway(Service('ridge',mode,HOME,1),contacts)
        self.ref={}

    def alias(self,j):
        return f'@{self.peer.side}{j.other}'

    def received(self,y,j,kind,x):
        if kind!='into':
            return super().received(y,j,kind,x)
        self.at(self.now+(200000 if self.mode=='us' else 30000),self.ack,y,x,j,kind)
        try:
            t=self.pair.dm(self.now/S,self.side,self.aliases[x],j.idx,self.wire[j.idx])
        except BufferError:
            self.count(j,'limited')
            return
        if t:
            assert t.target==self.peer.aliases[j.other]
            self.ref[j.idx]=t.ref
            self.wifi_to(j,0,self.peer.deliver_peer)

    def deliver_peer(self,j):
        # The sender code is the reply address. The ticket stays at ingress.
        size=len(f'@{self.peer.side}{j.user} ')+len(self.text(j))
        self.attempt(j,'out',0,j.other,bytes_on_air(self.mode,'data',size))

    def return_to_sender(self,j):
        # Shared attempt code calls this only on a local legacy ACK for a
        # requested DM and a successful Wi-Fi return transfer.
        if self.now>j.start+180*S:
            return
        msg=self.pair.notice(self.now/S,self.side,self.aliases[j.other],self.peer.ref[j.idx])
        if msg:
            assert msg.target==self.peer.aliases[j.user]
            n=bytes_on_air(self.peer.mode,'data',len(msg.text))
            self.peer.attempt(j,'notice',0,j.user,n)

    def group_in(self,g,j):
        try:
            t=self.pair.group(self.now/S,self.side,self.channel,j.idx,self.text(j))
        except BufferError:
            self.count(j,'limited')
            return
        if t:
            assert t.target==self.peer.channel
            self.wifi_to(j,0,self.peer.deliver_group)

    def deliver_group(self,j):
        size=5+len(self.text(j))+(6 if self.mode=='us' else 0)
        self.air_send(0,USERS[::4],bytes_on_air(self.mode,'group',size),self.group_heard,(j,),self.now+5*S)

    def load(self,seed,rate):
        for j in workload(seed,rate,{}):
            if j.kind in ('out','group_out') or (j.kind=='into' and self.style=='groups'):
                continue
            if j.kind=='group_in':
                j=replace(j,leg=(0,)*len(USERS[::4]))
            self.at(j.start,self.offer,j)
        for hour in range(4):
            self.at(FIRST+hour*H+self.ad_rng.randrange(H),self.advertise)


def trial(seed,rate,plan):
    a,b=PeerRadio('us',seed,plan),PeerRadio('mediumfast',seed+800000,plan)
    a.peer,b.peer=b,a
    a.pair=b.pair=Pair(a.gw,b.gw,((x,y) for x in a.aliases.values() for y in b.aliases.values()),CHANNELS)
    a.load(seed,rate)
    b.load(seed+800000,rate)
    # Separate carriers, one event clock. One inter-board transfer per
    # admitted original and one for any requested report.
    while a.events or b.events:
        edge=min((x for x in (a,b) if x.events),key=lambda x:x.events[0][0])
        now,_,fn,args=heappop(edge.events)
        if now>=STOP:
            break
        a.now=b.now=now
        fn(*args)
    for x,y in ((a,b),(b,a)):
        c=x.c
        assert c['into_notice180']<=min(c['into_ask'],y.c['out_rx180'])
        assert y.c['out_heard60']<=c['in_listeners']
        yield x.side,Counter(dm=c['into'],ack60=c['first_ack60'],delivered10=y.c['out_rx10'],
                             delivered60=y.c['out_rx60'],requested=c['into_ask'],
                             reported180=c['into_notice180'],groups=c['group_in'],
                             listeners=c['in_listeners'],heard60=y.c['out_heard60'],
                             limited=c['limited'],gateway_us=x.tx_by[0],legacy_us=c['legacy_us'],
                             local=c['local'],local_proof60=c['local_proof60'])


def sweep(seeds):
    for load,rate in LOADS.items():
        for plan in ('groups','plain','select','every'):
            for seed in seeds:
                for origin,c in trial(seed,rate,plan):
                    yield dict(load=load,plan=plan,origin=origin,seed=seed,**c,
                               license='CC BY 4.0, Jonathan Yantis')


def summarize(rows):
    grouped=defaultdict(list)
    for row in rows:
        grouped[row['load'],row['plan'],row['origin']].append(row)
    for (load,plan,origin),group in grouped.items():
        n=len(group)
        assert len({x['seed'] for x in group})==n
        c={k:sum(int(x[k]) for x in group) for k in group[0]
           if k not in ('seed','load','plan','origin','license')}
        def pct(k,base='dm'):
            return round(100*c[k]/c[base],3) if c[base] else ''
        yield dict(load=load,plan=plan,origin=origin,seeds=n,hours=2*n,dm_h=c['dm']/(2*n),
                   first_ack60_pct=pct('ack60'),delivered10_pct=pct('delivered10'),
                   delivered60_pct=pct('delivered60'),notice180_pct=pct('reported180','requested'),
                   group60_pct=pct('heard60','listeners'),local60_pct=pct('local_proof60','local'),
                   gateway_tx_s_h=round(c['gateway_us']/(4*n*S),3),
                   legacy_tx_s_h=round(c['legacy_us']/(4*n*S),3),**c,license=group[0]['license'])


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--per-seed')
    args=cli.parse_args()
    rows=list(sweep(SEEDS))
    if args.per_seed:
        with open(args.per_seed,'w',newline='') as stream:
            write(stream,rows)
    write(sys.stdout,list(summarize(rows)))
