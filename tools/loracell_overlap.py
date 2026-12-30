# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Small event-model extension for overlapping, single-channel repeaters.

The historical pipeline still uses Mesh. This model adds physical reception by
several repeaters, per-receiver flood suppression, overheard relay echoes and
duplicate accounting. It does not run either firmware or model precise CAD.
"""
from collections import defaultdict
import random

import loracell_mesh as mesh
from loracell_mesh import Packet, START, END, S, t


class Overlap(mesh.Mesh):
    # Preserve the original study. New receiver studies let neighbors hear
    # a last-attempt flood even if its destination decoded that same frame.
    continue_after_goal=False

    def attempt_limit(self,x):
        # ReliableRouter also requests reliable delivery of a text DM's ACK.
        return 5 if x.kind in ('data','ack') and not x.index else 3

    def __init__(self,a,seed,overlap=1/3,routers=False):
        super().__init__(a,seed)
        self.backup={}
        rng=random.Random(seed+918273)
        for u in sorted(self.m.enrolled):
            i=self.m.home[u]
            # A leaf's alternate receiver is its own hub. A ridge client
            # can reach an adjacent ridge, never a shortcut across a pass.
            possible=[j for j in self.near[i][1:] if j in t.HUBS and
                      (mesh.CLIENT!=36 or i not in t.HUBS or i//3==j//3)]
            if rng.random()<overlap and possible:
                self.backup[u+mesh.CLIENT]=rng.choice(possible)
        self.c['overlap_clients']=len(self.backup)
        self.routers=routers
        self.waiting={}
        self.pending={}
        self.forwarded=set()
        self.group_reach={}
        self.opportunities=defaultdict(set)
        self.offpath=random.Random(seed+718201)
        self.slot=int(7.6+3.5*(1<<mesh.PHY[a.mode][0])*1000/mesh.PHY[a.mode][1])*1000

    def footprint(self,src,i):
        if src in self.backup:
            return i,self.backup[src]
        return super().footprint(src,i)

    def sensed(self,src,i,span):
        if src in self.backup and not self.a.ideal:
            return max(self.local[j] for j in span)
        return super().sensed(src,i,span)

    def hear(self,src,dst,lost):
        if (src<mesh.CLIENT<=dst or dst<mesh.CLIENT<=src):
            station,u=sorted((src,dst))
            if station!=self.site(u):
                if self.backup.get(u)!=station or self.rng.random()<.25:
                    return False
        return super().hear(src,dst,lost)

    def router(self,i):
        return self.routers or i in t.HUBS

    def queue(self,x,delay=0):
        src=x.path[x.index]
        if src<mesh.CLIENT:
            if self.us:
                duration=self.frame_airtime(x,x.index if x.seen is not None else max(0,len(x.path)-x.index-2))
                # Repeater defaults use different random airtime multipliers.
                wait=self.rng.randrange(1+(5 if x.seen is not None else 3)*duration//2)
            else:
                # Wider windows for stronger links. The link class stands
                # in for measured SNR. Hubs use the earlier ROUTER window.
                cw=6 if src in t.HUBS or t.band(src)=='town' else 4
                wait=self.slot*(self.rng.randrange(2*cw) if self.router(src)
                                else 16+self.rng.randrange(1<<cw))
            if x.seen is not None:
                self.pending[x.kind,x.post,src]=x
        else:
            wait=self.rng.randrange(10000,max(30000,self.period//2)) if self.us else (
                self.slot*self.rng.randrange(8))
        self.at(self.now+delay+wait,self.start,x)

    def start(self,x):
        src=x.path[x.index]
        key=x.kind,x.post,src
        if getattr(x,'cancelled',False):
            return
        if x.tries>1 and not self.us and self.waiting.get(key) is not x:
            return
        before=self.c['tx_frames']
        super().start(x)
        if self.c['tx_frames']!=before:
            if self.pending.get(key) is x:
                del self.pending[key]
            if self.waiting.get(key) is x:
                del self.waiting[key]
            if x.tries>1:
                self.c['repeat_tx']+=1

    def echo(self,x,src,lost):
        if self.us or not x.index:
            return
        previous=x.path[x.index-1]
        key=x.kind,x.post,previous
        if key in self.waiting and self.hear(src,previous,lost):
            del self.waiting[key]
            self.c['echo_stop']+=1

    def finish(self,x,lost):
        src=x.path[x.index]
        self.echo(x,src,lost)
        if x.seen is not None:
            return self.flood(x,lost)
        p=x.post
        dst=x.path[x.index+1]
        ok=self.hear(src,dst,lost)
        if getattr(x,'terminal',False):
            # One last local ACK to silence a direct peer or immediate
            # relayer. Never credit it as a DM receipt or ACK it again.
            self.c['terminal_tx']+=1
            if ok:
                self.waiting.pop(('ack',p,dst),None)
            return
        # A directed frame may be decoded at many repeaters. Only the
        # matching path hash / next hop forwards. Sample these diagnostic
        # copies separately so the counter never changes a routing draw.
        for j in self.footprint(src,self.site(src)):
            if j==src or j==dst or j in lost or (x.index and j==x.path[x.index-1]):
                continue
            if src<mesh.CLIENT:
                a,b=self.links[src,j]
                heard=self.offpath.randrange(100)>=t.erasure(self.case,a,b,9,self.now//mesh.B)
            else:
                heard=self.offpath.random() < (.75 if self.backup.get(src)==j else .95)
            self.c['other_direct_rx']+=heard
        origin=x.kind=='data' and x.index==0
        if self.us:
            if origin and x.tries<self.a.attempts:
                # Application retries use distinct MeshCore attempt numbers.
                delay=max(4*S,2*len(x.path)*(self.period+200000))
                self.queue(Packet(x.kind,p,x.path,x.expiry,0,x.tries+1),delay)
        elif ((x.kind in ('data','ack') and not x.index) or
              (dst<mesh.CLIENT and x.index+2<len(x.path))) and x.tries<self.attempt_limit(x):
            # A next-hop RX is not an implicit ACK. Wait for a decoded
            # rebroadcast or the returning ACK. Last attempt floods.
            retry=Packet(x.kind,p,x.path,x.expiry,x.index,x.tries+1)
            self.waiting[x.kind,p,src]=retry
            self.queue(retry,2*self.period+(32+16+32)*self.slot+300000)
        if not ok:
            return
        if x.kind=='ack':
            self.waiting.pop(('data',p,dst),None)
            if not self.us and dst>=mesh.CLIENT:
                last=Packet('ack',p,(dst,src),x.expiry)
                last.terminal=True
                self.queue(last)
        if x.index+2<len(x.path):
            key=x.kind,p,dst
            if not self.us and key in self.forwarded:
                self.c['direct_duplicate']+=1
                # A repeated original may request another relay. A repeated
                # intermediate hop with the same ID is filtered.
                if x.index or key in self.waiting:
                    return
            self.forwarded.add(key)
            self.queue(Packet(x.kind,p,x.path,x.expiry,x.index+1))
        else:
            self.arrived(x)

    def arrived(self,x):
        p=x.post
        if x.kind=='data' and p in self.done:
            self.c['duplicate_dm']+=1
        if x.kind=='ack':
            self.c['duplicate_ack']+=p in self.ack
            self.waiting.pop(('data',p,p.sender+mesh.CLIENT),None)
        super().arrived(x)

    def receive_group(self,p,src,i,lost):
        if p not in self.group_reach:
            targets=defaultdict(list)
            for j,users in p.targets.items():
                for u in users:
                    if u!=p.sender:
                        targets[j].append(u)
                        if u+mesh.CLIENT in self.backup:
                            targets[self.backup[u+mesh.CLIENT]].append(u)
            self.group_reach[p]=targets
        useful=False
        scored=p.topic=='regional' and START<=p.born<END
        for u in self.group_reach[p][i]:
            if src>=mesh.CLIENT and (not self.a.peers or self.m.home[u]!=i):
                continue
            later=u in self.opportunities[p]
            self.opportunities[p].add(u)
            if not self.hear(src,u+mesh.CLIENT,lost):
                continue
            if u in p.heard:
                self.c['listener_dupes']+=scored
                continue
            p.heard.add(u)
            useful=True
            if scored:
                self.c['later_rx']+=later
                for k in (10,30,60):
                    self.c['regional'+str(k)]+=self.now-p.born<=k*S
                self.c['regional_same']+=self.now//mesh.B==p.born//mesh.B
        return useful

    def flood(self,x,lost):
        src=x.path[-1]
        i=self.site(src)
        p=x.post
        gained=False
        if x.goal is None:
            gained=self.receive_group(p,src,i,lost)
        elif x.goal>=mesh.CLIENT and (src<mesh.CLIENT or self.a.peers):
            dest=self.site(x.goal)
            if (dest==i or self.backup.get(x.goal)==src) and self.hear(src,x.goal,lost):
                # The first copy delivers the private object. Independent
                # branches still run, consume airtime and reach the target.
                if x.goal not in x.seen:
                    x.seen.add(x.goal)
                    self.arrived(Packet(x.kind,p,x.path+(x.goal,),x.expiry))
                else:
                    self.c['duplicate_goal']+=1
                if not self.continue_after_goal:
                    return
        targets=self.near[i][1:] if src<mesh.CLIENT else self.footprint(src,i)
        for j in targets:
            if not self.hear(src,j,lost):
                continue
            key=x.kind,p,j
            if j in x.seen:
                self.c['relay_dupes']+=1
                queued=self.pending.get(key)
                if queued is not None and not self.us:
                    if x.index+1<queued.index:
                        queued.path=x.path+(j,)
                        queued.index=x.index+1
                        self.c['upgrade']+=1
                    elif not self.router(j):
                        queued.cancelled=True
                        del self.pending[key]
                        self.c['cancelled']+=1
                continue
            x.seen.add(j)
            if j==x.goal:
                self.arrived(Packet(x.kind,p,x.path+(j,),x.expiry))
                gained=True
            elif (self.us and x.index<32) or x.index<self.hops:
                if key in self.pending:
                    self.c['relay_dupes']+=1
                    continue
                self.queue(Packet(x.kind,p,x.path+(j,),x.expiry,x.index+1,seen=x.seen,goal=x.goal))
                gained=True
        if src<mesh.CLIENT and x.kind=='group' and p.topic=='regional' and START<=p.born<END:
            self.c['regional_relays']+=1
            self.c['no_progress']+=not gained
