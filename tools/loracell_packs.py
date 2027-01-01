#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Generated measurements CC BY 4.0.
"""Portable LC star. Native clients and desk, offline scheduled RF, real endpoint receipts."""
import argparse,hashlib,json,math,os,random,tempfile
from collections import Counter,defaultdict,deque
from heapq import heappop,heappush
from pathlib import Path
from multiprocessing import Pool
from typing import NamedTuple
from unittest.mock import patch

from lc_tak import client
from lc_tak.client import FIX,CHAT,ACK,POINT,HELP,CANCEL
from loracell_pack_links import (ALL,DESK,START,END,FIRST,LAST,S,H,CUT,BACK,
    Custody,Calendar,Mobility,PROFILES,GUARD,lead,site,team,rf)

SEEDS=(61305,61319,61330,61342)
HOLD=(61343,61353,61356,61359)
PRIORITY={HELP:0,CANCEL:0,ACK:1,CHAT:2,POINT:3,FIX:4}

def provision(users,full):
    keys=defaultdict(dict)
    for u in users:
        for link in [(u,DESK),(DESK,u)]:
            keys[u][link]=keys[DESK][link]=os.urandom(32)
        for group in (team(site(u)),ALL) if u==lead(site(u)) else (team(site(u)),):
            key=os.urandom(32)
            for v in users:
                if group==ALL or team(site(v))==group:
                    keys[v][u,group]=key
            if full or u==lead(site(u)):
                keys[DESK][u,group]=key
    return keys

def order(f):
    return PRIORITY[f.kind],f.born,f.src,f.seq

class Inbox:
    """Keyed bounded waiting room. Never replace a parcel in custody."""
    def __init__(self,stats):
        self.items={}
        self.stats=stats

    def add(self,f,at):
        if at>=f.expiry:
            return
        key=(f.src,f.kind,0 if f.kind==FIX else f.seq)
        if key in self.items and self.items[key][0].born>=f.born:
            return
        if len(self.items)>=64 and key not in self.items:
            self.stats['overflow']+=1
            return
        self.items[key]=(f,at)
        self.stats['highwater']=max(self.stats['highwater'],len(self.items))

    def take(self,now,n):
        for k,(f,_) in list(self.items.items()):
            if now>=f.expiry:
                del self.items[k]
        ready=[(order(f),k) for k,(f,at) in self.items.items() if at<=now]
        return [self.items.pop(k)[0] for _,k in sorted(ready)[:n]]

class Pipe(Inbox):
    def __init__(self,stats):
        super().__init__(stats)
        self.link=Custody()
        self.last=0

    def pack(self,now,p):
        l=self.link
        for seq,item in list(l.pending.items()):
            if all(f.expiry<=now for f in item.items):
                del l.pending[seq]
        retry=next((x for x in l.pending.values() if now-x.sent>=p.service*S),None) if p.fast else l.due(now)
        if retry:
            retry.sent=now
            return retry,True
        if l.pending and l.seq-min(l.pending)>=8:
            return None,False
        contents=self.take(now,4)
        if not contents:
            return None,False
        assert all(len(f)==48 for f in contents)
        return l.insert(contents,24+48*len(contents),now),False

class Event(NamedTuple):
    id:int
    user:int
    dst:int
    born:int
    kind:int
    text:str
    category:str
    after:int

def plans(n,k,seed):
    out=[]
    def create(u,when,kind,text,category,dst=DESK,prior=0):
        # IDs do not change with service profile, loss or release time.
        e=Event(len(out)+1,u,dst,when,kind,text,category,prior)
        out.append(e)
        return e.id
    for i in range(n):
        a=lead(i)
        rng=random.Random(seed+3171*i)
        for h in range(17,21):
            t=h*H
            for j in range(k):
                create(a+j,t,CHAT,'Checking in','check')
            for m in range(3,60):
                if 10<=m<15:
                    continue
                create(a,t+(60*m+rng.randrange(60))*S,CHAT,'Update & OK','status')
            prev=0
            for j,msg in enumerate(('At junction','Use east trail','Copy','ETA?','Ten minutes','Received')):
                src,dst=(DESK,a) if j%2 else (a,DESK)
                prev=create(src,t+600*S,CHAT,msg,'chat',dst,prev)
            for j in range(3):
                create(a,t+1200*S,POINT,'','point',team(i))
            create(a,t+1200*S,HELP,'HELP','help')
            create(a,t+1260*S,CANCEL,'CANCEL','cancel')
    return [x for x in out if FIRST<=x.born<END]

def coverage(events,limit,start=START,end=END):
    total=0
    right=start
    for at,born in events:
        assert at>=born
        until=min(end,born+limit*S)
        total+=max(0,until-max(at,right))
        right=max(right,until)
    return total

class Study:
    def __init__(self,profile,scene,n,k,seed,lib,root,blackout=False):
        self.name,self.p=profile,PROFILES[profile]
        self.cal=Calendar(self.p,n,k)
        if self.cal.slack<0:
            raise ValueError('unbookable timing')
        self.scene,self.n,self.k,self.seed=scene,n,k,seed
        self.blackout=blackout
        self.mob=Mobility(seed,scene)
        self.sites=range(n)
        self.packs={i:tuple(range(lead(i),lead(i)+k)) for i in self.sites}
        self.users=tuple(u for pack in self.packs.values() for u in pack)
        self.c=Counter()
        self.hist=defaultdict(Counter)
        self.pending=defaultdict(deque)
        self.q={(i,up):Pipe(self.c) for i in self.sites for up in (True,False)}
        self.dl=[Inbox(self.c) for i in self.sites]
        self.echo=[Inbox(self.c) for i in self.sites]
        self.granted={}
        self.events=plans(n,k,seed)
        self.byid={e.id:e for e in self.events}
        self.trace=hashlib.sha256(repr(self.events).encode()).hexdigest()
        self.queue=[]
        self.next={}
        for e in self.events:
            if e.after:
                self.next[e.after]=e.id
            else:
                heappush(self.queue,(e.born,e.id))
        self.ready={}
        self.first={}
        self.confirmed={}
        self.sent=Counter()
        self.points=defaultdict(dict)
        self.tracks=defaultdict(list)
        self.viewers={}
        for u in self.users:
            self.viewers[u]=[v for v in self.users if u!=v and (site(v)==site(u) or u==lead(site(u)))]
            if not self.p.leaders or u==lead(site(u)):
                self.viewers[u].append(DESK)
        keys=provision(self.users,not self.p.leaders)
        self.nodes={u:client.Client(lib,u,root/str(u),keys[u],defaultdict(list)) for u in self.users+(DESK,)}
        for node in self.nodes.values():
            ok=lib.lc_messages(node.ptr,self.p.dms) and lib.lc_points(node.ptr,self.p.attempts)
            assert ok==1
        self.node_tx=Counter()
        self.tower_tx=Counter()
        self.on_air=None

    def close(self):
        for q in self.nodes.values():
            q.close()
        self.mob.access_loss.cache_clear()

    def submit(self,now):
        while self.queue and self.queue[0][0]<=now:
            birth,seq=heappop(self.queue)
            e=self.byid[seq]
            self.ready[seq]=birth
            wire=self.nodes[e.user].submit(e.kind,e.dst,seq,birth,e.text)
            assert wire.seq==seq and wire.born==birth and wire.dst==e.dst
        f=self.nodes[DESK].poll(now)
        if f:
            self.sent[f.seq]+=1
            self.q[site(f.dst),False].add(f,now+300000)

    def received(self,u,f,at):
        if at>=f.expiry:
            return
        if f.kind==FIX:
            assert u in self.viewers[f.src]
        elif f.kind==POINT:
            assert (u==DESK or site(u)==site(f.src)) and u!=f.src
        else:
            assert u==f.dst
        if self.blackout and f.kind==ACK:
            self.c['suppressed']+=1
            return
        code,xml,reply=self.nodes[u].accept(f,at)
        assert code>=0,(u,f.kind,f.src,f.dst)
        if code in (1,2):
            client.verify(f,xml,'' if f.kind==FIX else self.byid[f.seq].text)
            self.c['xml']+=1
        if code==1:
            if f.kind==FIX:
                q=self.tracks[f.src,u]
                assert not q or (q[-1][1]<f.born and q[-1][0]<=at)
                q.append((at,f.born))
            else:
                assert f.kind==POINT and u not in self.points[f.seq]
                self.points[f.seq][u]=at
        elif code==2:
            assert f.seq not in self.first and f.seq in self.ready and f.dst==self.byid[f.seq].dst
            self.first[f.seq]=at
            if f.seq in self.next:
                heappush(self.queue,((at+5*S+999)//1000*1000,self.next[f.seq]))
        elif code==4:
            assert f.seq in self.first
            self.c['duplicate']+=1
        elif code==3:
            e=self.byid[f.seq]
            assert f.kind==ACK and e.user==u and e.dst==f.src and f.seq not in self.confirmed
            assert f.born==self.ready[f.seq] and self.first[f.seq]<at<f.expiry
            self.confirmed[f.seq]=at
        if reply:
            if u==DESK:
                self.q[site(reply.dst),False].add(reply,at+300000)
            else:
                self.pending[u].append(reply)

    def route(self,i,f,at):
        if f.kind in (FIX,POINT) and self.k>1:
            self.dl[i].add(f,at)
        if f.kind!=FIX or not self.p.leaders or f.src==lead(i):
            self.q[i,True].add(f,at+35000)

    def transmit(self,i,u,f,at,j):
        assert f.src==u and f.born<=at<f.expiry and self.granted[u]
        elapsed=rf(self.p.access,64)
        assert elapsed+GUARD<=self.cal.ul
        if self.on_air is not None: self.on_air[i].append((at,at+elapsed))
        self.node_tx[u]+=elapsed
        self.c['user_tx']+=elapsed
        if f.kind not in (FIX,ACK):
            self.sent[f.seq]+=1
        if self.mob.access(u,at,self.p.access,1,j):
            self.route(i,f,at+elapsed)
        else:
            self.c['client_loss']+=1

    def upload(self,i,base):
        c=self.cal
        p=self.p
        grant,access,_=c.at(i)
        pack=self.packs[i]
        if base%(10*S)==0 or p.refresh:
            grant_tx=rf(9,160 if base%(60*S)==0 else 152)
            if self.on_air is not None: self.on_air[i].append((base+grant,base+grant+grant_tx))
            self.c['grant_tx']+=grant_tx
            self.tower_tx[i]+=grant_tx
            for u in pack:
                got=self.mob.access(u,base+grant,9,2,0)
                self.granted[u]=got or (base%(10*S)!=0 and self.granted[u])
                self.c['grant_miss']+=not self.granted[u]
        step=base//(S*p.service)
        local=(base%H)//(S*p.service)
        # Advertised assignments only. No observation of other handsets' queues.
        if local*p.service<180 and c.mail==1:
            owners=[pack[local%self.k]]
        else:
            extra=int(p.second and local*p.service>=180)
            rot=min(c.mail-1-extra,self.k-1)
            owners=[pack[0]]*(1+extra)+[pack[1+(local*rot+j)%(self.k-1)] for j in range(rot)]
        assert len(owners)<=c.mail and len(set(owners))>=len(owners)-int(p.second)
        for j,u in enumerate(owners):
            at=base+access+j*c.ul
            if self.granted[u]:
                q=self.pending[u]
                while q and q[0].expiry<=at:
                    q.popleft()
                f=q.popleft() if q else self.nodes[u].poll(at)
                if f:
                    self.transmit(i,u,f,at,j)
        for j,u in enumerate(pack[step%c.steps::c.steps]):
            at=base+access+(j+c.mail)*c.ul
            assert at+c.ul<=base+access+c.us
            f=self.nodes[u].submit(FIX,ALL if u==lead(i) else team(i),base//S,base)
            if START<=base<END:
                self.c['offers_fix']+=1
            if self.granted[u]:
                self.transmit(i,u,f,at,j+c.mail)

    def hop(self,i,j,up,base):
        now=base+self.cal.trunk(i,j,up)
        q=self.q[i,up]
        other=self.q[i,not up].link
        packet,retry=q.pack(now,self.p)
        reported=other.report(now)
        if not packet and not reported and now-q.last<60*S:
            return
        q.last=now
        size=packet.size if packet else 52
        tx=rf(self.p.relay,size)
        assert tx+GUARD<=self.cal.tr and size<=216
        self.c['retry']+=retry
        if self.on_air is not None: self.on_air[i%self.p.banks].append((now,now+tx))
        self.c['relay_tx']+=tx
        if up:
            self.tower_tx[i]+=tx
        self.c['tr_tx']+=1
        if not self.mob.feeder(i,now,self.p.relay,j,up):
            self.c['tr_lost']+=1
            return
        other.confirm(reported)
        at=now+tx
        if not packet or not q.link.hear(packet,at):
            return
        for f in packet.items:
            if at<f.expiry:
                self.deliver_packet(i,up,f,at)

    def deliver_packet(self,i,up,f,at):
        if up:
            self.received(DESK,f,at)
            if f.kind==FIX and f.src==lead(i):
                for x in self.sites:
                    if x!=i:
                        self.q[x,False].add(f,at+300000)
        else:
            self.dl[i].add(f,at+35000)

    def broadcast(self,i,base):
        c,p=self.cal,self.p
        start=base+c.at(i)[2]
        for j in range(p.down):
            at=start+j*c.dl
            batch=self.dl[i].take(at,2)
            # One blind delayed echo. No feedback from simulated listener state.
            if p.echo:
                more=self.echo[i].take(at,2-len(batch)) if len(batch)<2 else []
                for f in batch:
                    self.echo[i].add(f,base+p.service*S)
                batch+=more
            if not batch:
                break
            tx=rf(p.access,108 if len(batch)==2 else 64)
            assert tx+GUARD<=c.dl
            if self.on_air is not None: self.on_air[i].append((at,at+tx))
            self.c['down_tx']+=tx
            self.tower_tx[i]+=tx
            if self.mob.common(i,at,j):
                continue
            for u in self.packs[i]:
                if not self.granted[u] or not self.mob.access(u,at,p.access,3,j):
                    continue
                for f in batch:
                    if f.src!=u and (f.dst==u or f.dst>DESK):
                        self.received(u,f,at+tx)

    def run(self):
        for now in range(FIRST,LAST,self.p.service*S):
            self.submit(now)
            for i in self.sites:
                self.upload(i,now)
            for up in (True,False):
                for i in self.sites:
                    for j in range(self.p.parcels):
                        self.hop(i,j,up,now)
            for i in self.sites:
                self.broadcast(i,now)
        return self.score()

    def score(self):
        c=self.c
        for e in self.events:
            if not START<=e.born<END:
                continue
            if e.kind==POINT:
                dest=self.points[e.id]
                c['points']+=1
                c['point_n']+=self.k
                c['point60']+=sum(t-e.born<=60*S for t in dest.values())
                c['point180']+=len(dest)==self.k
                continue
            i=site(e.user if e.user!=DESK else e.dst)
            keys=['dm',e.category,'pack%d'%i]
            if i==0 and CUT<=e.born<BACK:
                keys.append('cut')
            for key in keys:
                c[key+'_n']+=1
                c[key+'_blocked']+=e.id not in self.ready
                c[key+'_sent']+=self.sent[e.id]>0
                c[key+'_got']+=e.id in self.first
                if e.id in self.confirmed:
                    lag=self.confirmed[e.id]-self.ready[e.id]
                    c[key+'_ack']+=1
                    c[key+'_60']+=lag<=60*S
                    if key=='dm':
                        self.hist['receipt'][math.ceil(lag/100000)]+=1
        worst=END-START+1
        for u,viewers in self.viewers.items():
            for v in viewers:
                seen=self.tracks[u,v]
                place='desk' if v==DESK else 'local' if site(u)==site(v) else 'remote'
                fresh=coverage(seen,60)
                if fresh<worst:
                    worst=fresh
                    pair=(u,v,place)
                for group in ('all',place):
                    c[group+'_time']+=END-START
                    c[group+'_fresh']+=fresh
                    c[group+'_live']+=coverage(seen,120)
                    c[group+'_miss']+=fresh<.95*(END-START)
                if site(u)==0 and v==DESK:
                    c['cut_time']+=BACK-CUT
                    c['cut_fresh']+=coverage(seen,60,CUT,BACK)
                if site(u)==0 and u!=DESK and v!=DESK and site(v)==0:
                    c['local_cut_time']+=BACK-CUT
                    c['local_cut_fresh']+=coverage(seen,60,CUT,BACK)
                if v==DESK:
                    c['desk_fix']+=sum(START<=born<END for at,born in seen)
        c['worst_us']=worst
        c['recovery_us']=next((at-BACK for at,born in self.tracks[1,DESK] if born>=BACK),END-BACK)
        c['radio_us']=sum(c[k] for k in ('user_tx','grant_tx','relay_tx','down_tx'))
        c['hot_us']=max(self.tower_tx.values())
        c['client_max_us']=max(self.node_tx.values())
        groups,seats=getattr(self,'traffic_shape',(self.n,self.k))
        assert c['dm_n']==getattr(self,'expected_dm',groups*(60+seats)*2) and c['points']==groups*6
        expected_fix=getattr(self,'expected_fix',self.n*self.k*(END-START)//(self.p.fix*S))
        assert c['offers_fix']==expected_fix
        expected=self.n*self.k*(self.k-1)+self.n*(self.n-1)*self.k+self.n*(1 if self.p.leaders else self.k)
        assert c['all_time']==expected*(END-START)
        assert c['dm_ack']<=c['dm_got']<=c['dm_sent']<=c['dm_n']-c['dm_blocked']
        return dict(profile=self.name,scene=self.scene,towers=self.n,users=self.k,seed=self.seed,
            trace=self.trace,worst_pair=pair,c=c,hist=self.hist,slack=self.cal.slack,
            reserve=self.cal.reserved,paths=self.cal.paths)

def trial(params):
    folder,profile,scene,n,k,seed,blackout=params
    out=folder/f'{profile}-{scene}-{n}-{k}-{seed}.json'
    assert not out.exists()
    lib=client.library(folder.parent/'companion.so')
    with tempfile.TemporaryDirectory(dir=folder.parent) as local:
        a=Study(profile,scene,n,k,seed,lib,Path(local),blackout)
        try:
            with patch.object(client,'coords',a.mob.coords):
                row=a.run()
        finally:
            a.close()
    with out.open('x') as fp:
        json.dump(row,fp,sort_keys=True)
    return row

def passes(c):
    return (100*c['dm_60']>=95*c['dm_n'] and 100*c['dm_ack']>=99*c['dm_n'],
            c['all_miss']==0 and 100*c['all_live']>=99*c['all_time'],
            100*c['point60']>=95*c['point_n'] and 100*c['point180']>=90*c['points'])

if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--profiles',nargs='+',choices=PROFILES,default=list(PROFILES))
    parser.add_argument('--towers',nargs='+',type=int,default=[3])
    parser.add_argument('--users',nargs='+',type=int,default=[8])
    parser.add_argument('--seeds',nargs='+',type=int,default=SEEDS)
    parser.add_argument('--scenes',nargs='+',choices=['route','stress','cut'],default=['route'])
    parser.add_argument('--workers',type=int,default=6)
    parser.add_argument('--blackout',action='store_true')
    a=parser.parse_args()
    a.folder.mkdir(exist_ok=True,parents=True)
    jobs=[]
    for s in a.seeds:
        for scene in a.scenes:
            for n in a.towers:
                for k in a.users:
                    for p in a.profiles:
                        if Calendar(PROFILES[p],n,k).slack>=0:
                            jobs.append((a.folder,p,scene,n,k,s,a.blackout))
    with Pool(a.workers) as pool:
        for j,r in enumerate(pool.imap_unordered(trial,jobs)):
            c=r['c']
            print(j+1,len(jobs),r['profile'],r['scene'],r['towers'],r['users'],r['seed'],
                ''.join('+' if x else '-' for x in passes(c)),c['dm_60'],c['dm_ack'],c['dm_n'],
                round(100*c['worst_us']/(END-START),2),round(100*c['all_live']/c['all_time'],2),
                c['point60'],c['point180'],round(c['radio_us']*3600/(LAST-FIRST)),flush=True)
