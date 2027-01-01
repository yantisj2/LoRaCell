#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulated data CC BY 4.0.
"""48 mobile TAK clients. Preserve six traffic sources even with three group audiences."""
import argparse, json, math, tempfile
from collections import deque
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_packs as w
import loracell_pack_links as links
from loracell_packs import client, FIX, POINT, S, H, FIRST, LAST, START, END, rf

SEEDS=w.SEEDS+w.HOLD+tuple(range(61401,61405))
DESK,ALL=49,56
TOWERS=range(3)
STEP=5*S

def physical(u):
    return (u-1)//16

def offers(width,seed):
    with patch.multiple(w,DESK=DESK,lead=lambda i:8*i+1,team=lambda i:50+(i*8)//width):
        return w.plans(6,8,seed)

class Schedule:
    def __init__(self,lanes,width):
        assert lanes in (1,2) and width in (8,16)
        self.lanes=lanes
        self.boards=range(3*lanes)
        self.paths=len(self.boards)+1
        self.per_tower=16//width
        self.ul=links.slot(9,64)
        self.dl=links.slot(9,108)
        self.tr=links.slot(7,216)
        self.grant=links.slot(9,160)
        self.start=275000
        self.up=1100000
        self.back=self.up+12*self.tr+300000
        self.d0=self.start+self.grant+12*self.ul+35000
        self.stop=max(self.back+12*self.tr,self.d0+10*self.dl)
        self.slack=STEP-300000-self.stop
        self.reserved=720*max(self.grant+12//lanes*self.ul+10*self.dl,24*self.tr)/S
        self.events=[]
        end={}
        def put(b,t,d,kind,i,j):
            assert t>=end.get(b,0) and t+d<=self.stop
            end[b]=t+d
            self.events.append((t,kind,i,j))
        for b in self.boards:
            put(b,self.start,self.grant,'grant',b,0)
            for sec in range(2*b//lanes,2*(b+1)//lanes):
                for j in range(6):
                    put(b,self.start+self.grant+(6*(sec%(2//lanes))+j)*self.ul,self.ul,'ul',sec,j)
            for j in range(10):
                put(b,self.d0+j*self.dl,self.dl,'dl',b,j)
        for up in (True,False):
            for i in TOWERS:
                for j in range(4):
                    put('tr',self.trunk(i*self.per_tower,j,up),self.tr,'send' if up else 'recv',i,j)
        self.events.sort()
        assert self.slack>=0

    def trunk(self,i,j,up):
        return (self.up if up else self.back)+(4*(i//self.per_tower)+j)*self.tr

class Route(links.Mobility):
    def __init__(self,seed,scene,cal):
        super().__init__(seed,'stress' if scene=='leak' else scene)
        self.leak=scene=='leak'
        self.cal=cal
        self.phase.update({u:links.draw(seed,u,55)*2*math.pi for u in range(25,49)})

    def access(self,u,at,sf,kind,j):
        if self.leak and kind==1:
            start=self.cal.up+4*physical(u)*self.cal.tr
            if start<at%STEP+rf(sf,64) and at%STEP<start+4*self.cal.tr:
                if links.draw(self.seed,104,u,at//STEP,j)<.1:
                    return False
        return super().access(u,at,sf,kind,j)

    def feeder(self,i,at,sf,j,up):
        t=i//self.cal.per_tower
        # Conservative extra erasure during reserved local transmit windows, even if idle.
        if self.leak and not up and self.cal.d0<at%STEP+self.cal.tr and at%STEP<self.cal.d0+10*self.cal.dl:
            if links.draw(self.seed,105,t,at//STEP,j)<.1:
                return False
        return super().feeder(t,at,sf,j,up)

def assignment(sec,step,j,boost):
    if not boost:
        return step%3+(j-3)*3
    # One formerly vacant upload per section per 15 s. Four leaders send per beat.
    phase=(step+sec//2+sec%2)%3
    if j==3:
        return 7 if phase==0 else 0
    return 2*phase+j-3

class Large(w.Study):
    def setup(self):
        self.traffic_shape=(6,8)
        self.boost=self.name.endswith('boost')
        if self.boost:
            assert self.k==8
            self.expected_fix=54*(END-START)//(15*S)
        self.mult=self.cal.per_tower
        self.lanes=self.cal.lanes
        self.sections=[tuple(range(i*8+1,i*8+9)) for i in range(6)]
        self.members={b:tuple(u for u in self.users if self.board(u)==b) for b in self.cal.boards}
        self.dl=[w.Inbox(self.c) for b in self.cal.boards]
        self.echo=[w.Inbox(self.c) for b in self.cal.boards]
        for i in self.sites:
            for d in (True,False):
                self.q[i,d]=self.q[i//self.mult*self.mult,d]
        self.fan={}
        for u in self.users:
            for kind,targets in ((FIX,self.viewers[u]),(POINT,self.packs[w.site(u)])):
                self.fan[u,kind]={self.board(v) for v in targets if v not in (u,DESK)}

    def board(self,u):
        return (u-1)//(16//self.lanes)

    def fanout(self,t,f,at):
        recipients=self.fan[f.src,f.kind] if f.kind in (POINT,FIX) else [self.board(f.dst)]
        for b in recipients:
            if b//self.lanes==t:
                self.dl[b].add(f,at)

    def route(self,i,f,at):
        if f.kind in (FIX,POINT):
            self.fanout(physical(f.src),f,at+35000)
        self.q[i,True].add(f,at+35000)

    def deliver_packet(self,i,up,f,at):
        if up:
            self.received(DESK,f,at)
            if f.kind==FIX and f.dst==ALL:
                for t in TOWERS:
                    if t*self.mult!=i:
                        self.q[t*self.mult,False].add(f,at+300000)
        else:
            self.fanout(i//self.mult,f,at+35000)

    def log_access(self,b,at,duration):
        if hasattr(self,'exposure') and b%self.lanes==0:
            self.exposure[b//self.lanes].append((at,at+duration))

    def grant(self,b,at,base):
        tx=rf(9,160 if base%(60*S)==0 else 152)
        self.log_access(b,at,tx)
        self.c['grant_tx']+=tx
        self.tower_tx[b//self.lanes*self.mult]+=tx
        for u in self.members[b]:
            got=self.mob.access(u,at,9,2,0)
            self.granted[u]=got or (base%(10*S)!=0 and self.granted[u])
            self.c['grant_miss']+=not self.granted[u]

    def uplink(self,sec,j,at,base):
        members=self.sections[sec]
        if j<3:
            local=(base%H)//STEP
            repeat=local*STEP>=180*S
            u=members[0] if j<=repeat else members[1+(local*(2-repeat)+j-1-repeat)%7]
            if not self.granted[u]:
                return
            q=self.pending[u]
            while q and q[0].expiry<=at:
                q.popleft()
            f=q.popleft() if q else self.nodes[u].poll(at)
        else:
            ix=assignment(sec,base//STEP,j,self.boost)
            if ix>=8:
                return
            u=members[ix]
            dest=ALL if u==w.lead(w.site(u)) else w.team(w.site(u))
            f=self.nodes[u].submit(FIX,dest,base//S,base)
            self.c['offers_fix']+=START<=base<END
        if f and self.granted[u]:
            self.log_access(self.board(u),at,rf(9,64))
            self.transmit(w.site(u),u,f,at,j)

    def down(self,b,j,at,base):
        batch=self.dl[b].take(at,2)
        more=self.echo[b].take(at,2-len(batch)) if len(batch)<2 else []
        for f in batch:
            self.echo[b].add(f,base+STEP)
        batch+=more
        if not batch:
            return
        tx=rf(9,108 if len(batch)==2 else 64)
        t=b//self.lanes
        self.log_access(b,at,tx)
        self.c['down_tx']+=tx
        self.tower_tx[t*self.mult]+=tx
        if self.mob.common(t,at,j):
            return
        for u in self.members[b]:
            if not self.granted[u] or not self.mob.access(u,at,9,3,j):
                continue
            for f in batch:
                if f.src!=u and f.dst in (u,ALL,w.team(w.site(u))):
                    self.received(u,f,at+tx)

    def run(self):
        self.setup()
        recent=[deque() for t in TOWERS]
        sums=[0]*3
        for base in range(FIRST,LAST,STEP):
            self.submit(base)
            old=self.tower_tx.copy()
            for offset,kind,i,j in self.cal.events:
                at=base+offset
                if kind=='grant':
                    self.grant(i,at,base)
                elif kind=='ul':
                    self.uplink(i,j,at,base)
                elif kind=='dl':
                    self.down(i,j,at,base)
                else:
                    self.hop(i*self.mult,j,kind=='send',base)
            for t in TOWERS:
                ix=t*self.mult
                delta=self.tower_tx[ix]-old[ix]
                recent[t].append(delta)
                sums[t]+=delta
                if len(recent[t])>720:
                    sums[t]-=recent[t].popleft()
                self.c['site_hour_us']=max(self.c['site_hour_us'],sums[t])
        row=self.score()
        row.update(towers=3,users=16,group=self.k,radios=self.lanes+1)
        return row

def trial(job,exposure=None,boost=False):
    folder,r,width,scene,seed,blackout=job
    profile=f'r{r}'+('boost' if boost else '')
    out=folder/f'{profile}-{scene}-{width}-{seed}.json'
    assert not out.exists()
    lib=client.library(folder.parent/f'field{width}'/'companion.so')
    cal=Schedule(r-1,width)
    events=offers(width,seed)
    p=replace(w.PROFILES['mobile15'],parcels=4,down=10)
    with patch.dict(w.PROFILES,{profile:p}),patch.multiple(links,site=physical,DESK=DESK),patch.multiple(
            w,DESK=DESK,ALL=ALL,site=lambda u:(u-1)//width,lead=lambda i:width*i+1,
            team=lambda i:50+i,plans=lambda *_:events,Calendar=lambda *_:cal,
            Mobility=lambda s,c:Route(s,c,cal)),tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        a=Large(profile,scene,48//width,width,seed,lib,Path(tmp),blackout)
        if exposure is not None:
            a.exposure=exposure
        try:
            with patch.object(client,'coords',a.mob.coords):
                row=a.run()
        finally:
            a.close()
    if exposure is not None:
        return row
    with out.open('x') as f:
        json.dump(row,f,sort_keys=True)
    return row

if __name__=='__main__':
    if not __debug__:raise SystemExit('Assertions required')
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--radios',type=int,nargs='+',choices=[2,3],default=[2,3])
    parser.add_argument('--width',type=int,nargs='+',choices=[8,16],default=[8,16])
    parser.add_argument('--scenes',nargs='+',choices=['route','stress','leak','cut'],default=['route','stress'])
    parser.add_argument('--seeds',type=int,nargs='+',default=SEEDS)
    parser.add_argument('--workers',type=int,default=8)
    parser.add_argument('--boost',action='store_true')
    parser.add_argument('--blackout',action='store_true')
    a=parser.parse_args()
    if a.boost: assert a.width==[8]
    a.folder.mkdir(exist_ok=True,parents=True)
    from functools import partial
    with Pool(a.workers) as pool:
        for r in a.radios:
            jobs=[(a.folder,r,k,c,s,a.blackout) for s in a.seeds for c in a.scenes for k in a.width]
            for x in pool.imap_unordered(partial(trial,boost=a.boost),jobs):
                c=x['c']
                print(r,x['group'],x['scene'],x['seed'],w.passes(c),c['dm_60'],c['dm_ack'],
                      round(c['worst_us']/72000000,2),c['point60'],c['point180'],
                      round(c['site_hour_us']/S),flush=True)
