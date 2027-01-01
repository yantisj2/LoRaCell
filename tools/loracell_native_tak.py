#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Native TAK endpoint study. Python owns the virtual clock, RF and scripted users."""
import argparse
import json
import math
import random
import statistics
import tempfile
from collections import Counter, defaultdict, deque
from heapq import heappush, heappop
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from typing import NamedTuple
from unittest.mock import patch
import loracell_windows as w
from loracell_windows import t, START, END, S, H, B
from loracell_windows_run import SEEDS, KEYS, check
from loracell_window_tak import Crews, fresh_time
from lc_tak.client import (FIX, CHAT, ACK, POINT, HELP, CANCEL, DESK,
                           audience, team, library, Client, provision, verify)

LEADS=(1,7)
SITES=(8,12)
CUT=START+15*60*S
RESTORE=CUT+15*60*S
LOSSES=t.erasure
def outage(case,x,y,sf,tick):
    if x==8 and CUT<=tick*B<RESTORE:
        return 100
    return LOSSES(case,x,y,sf,tick)

def site(user):
    return 8 if user<=6 else 12

class Offer(NamedTuple):
    seq:int
    who:int
    dst:int
    when:int
    kind:int
    text:str
    category:str

class Field(Crews):
    def __init__(self,m,params):
        self.m,self.sites,self.access,self.down=m,SITES,w.ACCESS,w.DOWN+2*w.F
        self.interval=int(m.profile)
        self.crew={i:tuple(m.talkers[i][:6]) for i in SITES}
        self.radio={1+k+6*j:u for j,i in enumerate(SITES) for k,u in enumerate(self.crew[i])}
        assert len(set(self.radio.values()))==12
        self.full=params.tracking!='leaders'
        self.cut=params.tracking=='cut'
        self.nodes={}
        params.instances=self.nodes
        self.cost=defaultdict(list)
        keys=provision(self.full)
        for u in range(1,14):
            self.nodes[u]=Client(params.lib,u,params.path/str(u),keys[u],self.cost)
        self.count=Counter()
        self.seen=defaultdict(list)
        self.plans={}
        self.ready={}
        self.calendar=[]
        self.next={}
        self.replies=defaultdict(deque)
        self.dl=defaultdict(dict)
        self.delivered={}
        self.returned={}
        self.points=defaultdict(dict)
        self.sent=Counter()
        self.sequence=0
        self.load()
        self.trace=w.signature((x.seq,x.who,x.dst,x.when,x.kind,x.text,x.category) for x in self.plans.values())
        self.lastfix={}
        self.recovered={}

    def plan(self,who,when,kind,text,cat,dst=DESK,prev=None):
        self.sequence+=1
        p=Offer(self.sequence,who,dst,when,kind,text,cat)
        self.plans[p.seq]=p
        if prev:
            self.next[prev]=p.seq
        else:
            heappush(self.calendar,(when,p.seq))
        return p.seq

    def load(self):
        rng=random.Random(self.m.a.seed+713907)
        for h in range(17,21):
            for lead in LEADS:
                start=h*H
                for u in range(lead,lead+6):
                    self.plan(u,start,CHAT,'Checking in','checkin')
                for minute in range(3,60):
                    if 10<=minute<15:
                        continue
                    self.plan(lead,start+(60*minute+rng.randrange(60))*S,CHAT,'Update & OK','probe')
                prior=None
                for j,msg in enumerate(('At junction','Use east trail','Copy','ETA?','Ten minutes','Received')):
                    src,dst=(DESK,lead) if j%2 else (lead,DESK)
                    prior=self.plan(src,start+600*S,CHAT,msg,'dialog',dst,prior)
                for j in range(3):
                    self.plan(lead,start+1200*S,POINT,'','point',team(lead))
                self.plan(lead,start+1200*S,HELP,'HELP','help')
                self.plan(lead,start+1260*S,CANCEL,'CANCEL','cancel')

    def pump(self,now):
        while self.calendar and self.calendar[0][0]<=now:
            born,seq=heappop(self.calendar)
            p=self.plans[seq]
            self.ready[seq]=born
            wire=self.nodes[p.who].submit(p.kind,p.dst,seq,born,p.text)
            assert wire.src==p.who and wire.dst==p.dst and wire.born==born and wire.seq==seq
        # The wired desk checks its own queue once a second.
        f=self.nodes[DESK].poll(now)
        if f:
            self.sent[f.seq]+=1
            self.route(0,site(f.dst),now+300000,f)

    def prepare(self):
        super().prepare()
        # Local application callbacks reserve no radio time and never send over RF.
        self.m.events=sorted(self.m.events+[('R',('desk',),k*S+50000,1,0) for k in range(10)],key=lambda e:e[2])

    def route(self,src,dst,at,f):
        if at<f.expiry:
            self.m.router.forward(src,at,t.tr.RECEIPT if f.kind==ACK else t.tr.DATA,f.expiry,(dst,),f)

    def enqueue(self,i,f,at):
        q=self.dl[i]
        key=(f.src,0) if f.kind==FIX else (f.src,f.seq,f.kind)
        if key in q and q[key][0].born>=f.born:
            return
        if len(q)>=32 and key not in q:
            self.count['dl_refused']+=1
            return
        q[key]=(f,at)

    def arrived_at_tower(self,i,f,at):
        if f.kind in (FIX,POINT):
            self.enqueue(i,f,at)
        if f.kind!=FIX or self.full or f.src in LEADS:
            self.route(i,0,at,f)

    def arrive(self,i,at,f):
        if i!=0:
            self.enqueue(i,f,at)
            return
        self.receive(DESK,f,at)
        if f.kind==FIX and f.src in LEADS:
            self.route(0,20-site(f.src),at+300000,f)

    def receive(self,u,f,at):
        if at>=f.expiry:
            return
        assert u==f.dst or (f.dst==16 or (f.dst==team(u) and u!=DESK) or
                          (u==DESK and f.dst>DESK and (self.full or f.kind==POINT)))
        code,xml,reply=self.nodes[u].accept(f,at)
        assert code>=0,(u,f.src,f.dst,f.kind)
        self.count['native_rx']+=1
        if code in (1,2):
            verify(f,xml,'' if f.kind==FIX else self.plans[f.seq].text)
            self.count['xml_verified']+=1
        if code==3:
            p=self.plans[f.seq]
            assert f.src==p.dst and u==p.who and f.seq not in self.returned
            assert f.born==self.ready[f.seq] and self.delivered[f.seq]<at<f.expiry
            self.returned[f.seq]=at
        elif code==1:
            if f.kind==FIX:
                key=(f.src,u)
                assert f.born>self.lastfix.get(key,0)
                self.lastfix[key]=f.born
                self.seen[key].append((at,f.born))
                if self.cut and f.src==1 and u==DESK and f.born>=RESTORE:
                    self.recovered.setdefault('fix',at-RESTORE)
            else:
                assert f.kind==POINT and u not in self.points[f.seq]
                self.points[f.seq][u]=at
        elif code==2:
            assert f.seq not in self.delivered and self.plans[f.seq].dst==u
            self.delivered[f.seq]=at
            if f.seq in self.next:
                # A reply is a separate user action, five seconds after first delivery.
                heappush(self.calendar,((at+5*S+999)//1000*1000,self.next[f.seq]))
        elif code==4:
            assert f.seq in self.delivered
            self.count['duplicate_receipts']+=1
        if reply:
            assert reply.src==u and reply.dst==f.src
            if u==DESK:
                self.route(0,site(f.src),at+300000,reply)
            else:
                self.replies[u].append(reply)

    def transmit(self,i,u,at,f):
        m=self.m
        physical=self.radio[u]
        assert f.src==u and f.born<=at<f.expiry
        m.audit(physical)
        before=m.stats['client_us']
        tx=t.tr.rf(8,64)
        m.stats['client_us']+=tx
        m.decoded=m.ul_ok(physical,8)
        m.stats['uplink_loss']+=int(not m.decoded)
        m.record(physical,'scheduled',before,False)
        if f.kind not in (FIX,ACK):
            self.sent[f.seq]+=1
        if START<=at<END:
            self.count['access_us']+=tx
            self.count['access_attempts']+=1
        if m.decoded and at+tx<f.expiry:
            self.arrived_at_tower(i,f,at+tx)

    def upload(self,i,now,width):
        if (i,now%B) not in self.active:
            return False
        lead=1 if i==8 else 7
        # Rotate the check-in opportunity among six clients for the first 180 s.
        u=lead+(((now%H)//(self.interval*S))%6 if now%H<180*S else 0)
        if self.m.hears(self.radio[u]):
            q=self.replies[u]
            while q and q[0].expiry<=now:
                q.popleft()
            f=q.popleft() if q else self.nodes[u].poll(now)
            if f:
                self.transmit(i,u,now,f)
        step=t.tr.rf(8,64)+self.m.guard
        assert (self.interval//5+1)*step<=width
        for j in range(self.interval//5):
            born=(now//(5*S)-j)*5*S
            if born<self.m.first*B:
                continue
            u=lead+born//(5*S)%6
            f=self.nodes[u].submit(FIX,audience(u),born//(5*S),born)
            if self.m.hears(self.radio[u]):
                self.transmit(i,u,now+step*(j+1),f)
        return True

    def broadcast(self,i,at,width):
        m=self.m
        q=self.dl[i]
        def rank(key):
            f=q[key][0]
            return (0 if f.kind in (HELP,CANCEL,ACK) else 1 if f.kind==FIX and f.src in LEADS
                    else 2 if f.kind==CHAT else 3 if f.kind==POINT else 4,f.born,f.seq)
        for start in (at,at+width//2):
            for k,(f,_) in list(q.items()):
                if f.expiry<=start:
                    del q[k]
            keys=sorted((k for k in q if q[k][1]<=start),key=rank)[:2]
            if not keys:
                return
            batch=[q.pop(k)[0] for k in keys]
            tx=t.tr.rf(8,64 if len(batch)==1 else 108)
            assert tx+m.guard<=width//2
            m.tx(i,tx,'down')
            m.stats['down_packets']+=1
            m.stats['double_down']+=len(batch)==2
            if START<=start<END:
                self.count['broadcast_us']+=tx
            bad=any(f.kind in (FIX,POINT) for f in batch) and m.rf.random()<m.a.common_loss
            for u,physical in self.radio.items():
                if site(u)!=i or bad or not m.receives(physical) or m.down.random()<m.a.dl_loss or not m.radio.pass_rf(physical,8,False):
                    continue
                for f in batch:
                    if f.src!=u and (f.dst>DESK or f.dst==u):
                        self.receive(u,f,start+tx)

    def score(self,c,hist):
        c.update(self.count)
        for seq,p in self.plans.items():
            if not START<=p.when<END:
                continue
            if p.kind==POINT:
                times=self.points[seq]
                c['points']+=1
                c['point_listeners']+=6
                c['point60']+=sum(at-p.when<=60*S for at in times.values())
                c['point_all']+=len(times)==6
                continue
            src=p.who if p.who!=DESK else p.dst
            labels=['tak',p.category,'alpha' if src<=6 else 'bravo']
            if src<=6 and CUT<=p.when<RESTORE:
                labels.append('affected')
            born=self.ready.get(seq)
            for k in labels:
                c[k+'_n']+=1
                c[k+'_blocked']+=born is None
                c[k+'_sent']+=self.sent[seq]>0
                c[k+'_delivery']+=seq in self.delivered
                if seq in self.returned:
                    lag=self.returned[seq]-born
                    c[k+'_ack']+=1
                    c[k+'_60']+=lag<=60*S
                    hist[k+'_ack'][math.ceil(lag/100000)]+=1
            if seq in self.delivered:
                hist['tak'][math.ceil((self.delivered[seq]-born)/100000)]+=1
        assert c['tak_n']==264 and c['points']==12
        for src in range(1,13):
            viewers=[u for u in self.radio if u!=src and (site(u)==site(src) or src in LEADS)]
            if self.full or src in LEADS:
                viewers.append(DESK)
            for u in viewers:
                times=self.seen[src,u]
                if u==DESK:
                    c['fix_n']+=240
                    for at,born in times:
                        if START<=born<END:
                            c['fix_desk']+=1
                            hist['fix'][math.ceil((at-born)/100000)]+=1
                c['viewer_us']+=END-START
                for limit in (60,120):
                    fresh=fresh_time(times,limit)
                    c[f'fresh{limit}_us']+=fresh
                    c[f'worst{limit}_gap']=max(c[f'worst{limit}_gap'],END-START-fresh)
        assert c['viewer_us']==(84 if self.full else 74)*(END-START)
        if self.cut:
            c['recovery_us']=self.recovered.get('fix',END-RESTORE)
        for op,values in self.cost.items():
            c[op+'_calls']=len(values)
            c[op+'_ns']=sum(values)
            c[op+'_median_ns']=int(statistics.median(values))
            c[op+'_p95_ns']=sorted(values)[math.ceil(.95*len(values))-1]

class Service(w.Service):
    params=None
    def install(self):
        super().install()
        self.crews=Field(self,self.params)
    def trunk(self,role,start,width):
        if role[0]=='desk':
            self.crews.pump(start)
            return
        super().trunk(role,start,width)
    def urgent(self,p):
        if getattr(p,'atak',False):
            return p.kind in (HELP,CANCEL) or (p.kind==ACK and self.crews.plans[p.seq].kind in (HELP,CANCEL))
        return super().urgent(p)

def run(args):
    folder,load,profile,tracking,seed=args
    job=load,profile,'ring',seed
    with tempfile.TemporaryDirectory(dir=folder.parent) as dbs:
        params=argparse.Namespace(path=Path(dbs),tracking=tracking,lib=library(folder.parent/'companion.so'),instances={})
        try:
            with patch.object(w,'Service',Service),patch.object(Service,'params',params), \
                    patch.object(t,'erasure',outage if tracking=='cut' else LOSSES):
                row=w.trial(job)
        finally:
            for node in params.instances.values():
                node.close()
    row['tracking']=tracking
    file=folder/f'{load}-{profile}-{tracking}-{seed}.json'
    with file.open('x') as fd:
        json.dump(row,fd,sort_keys=True)
    return row

if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('--loads',nargs='+',default=['light','busy'])
    p.add_argument('--profiles',nargs='+',default=['5','10','30'])
    p.add_argument('--tracking',nargs='+',choices=('full','leaders','cut'),default=['full','leaders','cut'])
    p.add_argument('--seeds',nargs='+',type=int,default=SEEDS)
    p.add_argument('--workers',type=int,default=7)
    a=p.parse_args()
    a.folder.mkdir(exist_ok=True,parents=True)
    jobs=[(a.folder,l,b,r,s) for s,r,l,b in product(a.seeds,a.tracking,a.loads,a.profiles)]
    rows=[]
    with Pool(a.workers) as workers:
        for row in workers.imap_unordered(run,jobs):
            rows.append(row)
            c=row['counts']
            print(len(rows),len(jobs),row['tracking'],row['workload'],row['profile'],row['seed'],
                  c['tak_n'],c['tak_ack'],c['tak_60'],c['xml_verified'],flush=True)
    check(rows)
