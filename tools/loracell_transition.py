#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""24-site migration with real R2 queues. No trace sampling or physical radios."""
import argparse
from collections import Counter
import csv
import hashlib
from heapq import heappop
from multiprocessing import Pool
import random
import sys
import tempfile
from unittest.mock import patch

import loracell_outage as base
from loracell_outage import t,op,r2,S,H,B
from loracell_compat import Trial as Access, START,END,FIRST,STOP,WIFI_US,WIFI_LOSS,mesh
from loracell_gateway_sim import bytes_on_air, ADVERT
from loracell_gateway import Gateway,Service,extension

NATIVE,IN,OUT,PAIR,LOCAL='native','inbound','outbound','paired','direct'
FLOWS=NATIVE,IN,OUT,PAIR,LOCAL
HUBS=t.HUBS
PLANS=('control','shared','zones-control','zones','priority','larger','phased')
LEVELS=('event','nine','ten','eleven','plus','edge','fourteen','double','triple')
FIELDS=('asked notice notice180 entered air_rx limited bus_failed handoff gateway_ack '
        'old_heard native_heard old_listeners native_listeners pubs old_pubs '
        'region60 history_peak status_peak gateway_us legacy_us max_edge_us '
        'active_links gw_forwarded gw_frames gw_retry_frames incumbent').split()


def study_matrix():
    """Each tuple is one run. A control is reused across matching policies."""
    for seed in r2.SEEDS[:8]:
        for level in ('event','nine','ten','eleven','plus','fourteen','double'):
            shares=[25,50,75,100] if level in ('fourteen','double') else [10,25,50,75,90,100]
            if level=='plus':
                shares.insert(0,0)
            for share in shares:
                yield seed,level,share,'shared'
                if share<100:
                    yield seed,level,share,'control'
                if level in ('event','plus','ten') and share<100:
                    yield seed,level,share,'phased'
                if level=='plus' and share in (25,50,75):
                    for option in ('zones','zones-control','priority'):
                        yield seed,level,share,option
                if level=='fourteen' and share in (25,50):
                    yield seed,level,share,'larger'


def rank_users(users,seed):
    """Order is nested across all cutovers and independent of the traffic."""
    order=[]
    for site,roster in enumerate(users):
        rng=random.Random(seed+93459+site*173)
        a=sorted(roster)
        rng.shuffle(a)
        order.extend(((i+rng.random())/len(a),u) for i,u in enumerate(a))
    return [u for _,u in sorted(order)]


def classify(src,dst,new,anchor):
    if src in new:
        return NATIVE if dst in new else OUT
    if dst in new:
        return IN
    return LOCAL if anchor[src]==anchor[dst] else PAIR


def enrolled(a,b,seed,share):
    """Existing inter-area pairs opt in together, in a stable order."""
    lo,hi=sorted((a,b))
    value=hashlib.sha256(f'{seed}/{lo}/{hi}'.encode()).digest()
    return int.from_bytes(value[:4],'big')*100 < share*(1<<32)


def destination(p):
    return next(iter(p.targets.values()))[0]


class Air(Access):
    """One gateway per catchment. Only legacy chat users contend here."""
    def __init__(self,m,h,users,mode):
        super().__init__(mode,(len(users),0,0,0),'parallel',m.a.seed+761*h)
        self.m,self.h=m,h
        self.now=FIRST
        self.ids={u:i for i,u in enumerate(users,10)}
        self.gateway=Gateway(Service('area'+str(h),mode,op.DOMAINS[h],1),
                             history_limit=512 if m.conversion[1]=='larger' else 384)
        self.acked=set()
        self.accepted=set()
        self.asked={}
        if users:
            rng=random.Random(7287+h*73+m.a.seed)
            for hour in range(4):
                self.at(FIRST+hour*H+rng.randrange(H),self.air_send,0,(),ADVERT[mode],None,(),STOP)
                for x in self.ids.values():
                    for j in range(3):
                        at=FIRST+hour*H+rng.randrange(H)
                        self.at(at,self.air_send,x,(),48,None,(),at+5*S)

    def advance(self,end):
        assert self.now<=end
        while self.events and self.events[0][0]<=end:
            self.now,_,fn,args=heappop(self.events)
            fn(*args)
        self.now=end

    def admit(self,p,ask=False):
        # All selected contacts are pre-approved. Only adapters normalize RF
        # repeats. Keep history and notice pressure on the real shared node.
        try:
            request=(p.sender,self.m.idx[p],destination(p)) if ask else None
            ref=self.gateway.admit(self.now/S,('msg',self.m.idx[p]),request)
        except BufferError:
            self.m.bridge_count(p,'limited')
            return False
        if not ref:
            return False
        if ask:
            self.asked[p]=ref
        c=self.m.counters
        c['history_peak']=max(c['history_peak'],len(self.gateway.seen))
        c['status_peak']=max(c['status_peak'],len(self.gateway.pending))
        return True

    def background(self,user,at,up):
        # Preserve RF demand on both incumbent edges. The distant incumbent
        # path is outside the study. Reserve data and ACK airtime regardless
        # of decode, with no synthetic delivery or gateway traffic credited.
        if at>=STOP:
            return
        x,y=self.ids[user],1
        if not up:
            x,y=y,x
        if 1 not in self.near[0]:
            for i in tuple(self.near[0]):
                self.near[i].add(1)
            self.near[1]=set(self.near[0])
        n=bytes_on_air(self.mode,'data',16)
        ack_at=at+mesh.air(self.mode,n)+250000
        self.at(at,self.air_send,x,(),n,None,(),at+5*S)
        self.at(ack_at,self.air_send,y,(),bytes_on_air(self.mode,'ack',0),None,(),ack_at+5*S)

    def begin(self,p):
        a=self.ids[p.sender]
        if p.topic=='event':
            listeners=tuple(self.ids[u] for u in self.m.old_group[p])
            receivers=listeners+((0,) if p.targets else ())
            self.air_send(a,receivers,bytes_on_air(self.mode,'group',22 if self.mode=='us' else 16),
                          self.hear_group,(p,),self.now+5*S)
            return
        kind=self.m.kind[p]
        u=destination(p)
        y=self.ids[u] if kind==LOCAL else 0
        tag=0 if y else (len(extension(self.m.names[u],op.DOMAINS[self.h]))+1 if kind==IN else 6)
        n=bytes_on_air(self.mode,'data',16+tag+3*(p in self.m.requested))
        self.attempt(p,a,y,n,1)

    def attempt(self,p,x,y,n,i):
        if p in self.acked or self.now>=p.expires:
            return
        self.air_send(x,(y,),n,self.hear_dm,(p,x),min(self.now+5*S,p.expires))
        if x and i<(3 if self.mode=='us' else 5):
            ms=mesh.air(self.mode,n)//1000
            pause=500+6*ms+250 if self.mode=='us' else 4500+2*ms+56*12
            self.at(self.now+pause*1000,self.attempt,p,x,y,n,i+1)

    def hear_dm(self,y,p,x):
        self.at(self.now+(200000 if self.mode=='us' else 30000),self.ack,y,x,p)
        if p in self.accepted:
            return
        self.accepted.add(p)
        m=self.m
        if not y:
            m.bridge_count(p,'air_rx')
            if self.admit(p,p in m.requested):
                m.bus(self.h,self.now,p,m.inject)
            return
        # Only actual recipient reception can release the next turn.
        m.got[p]=self.now
        if p in m.replies:
            nxt,delay=m.replies[p]
            nxt.born=self.now+delay
            nxt.expires=nxt.born+H
            if nxt.born<STOP:
                assert nxt.sender==destination(p)
                self.at(nxt.born,self.originate,nxt)

    def originate(self,p):
        self.m.started.add(p)
        self.begin(p)

    def ack(self,x,y,p):
        self.air_send(x,(y,),bytes_on_air(self.mode,'ack',0),self.hear_ack,(p,),self.now+5*S)

    def hear_ack(self,y,p):
        if p in self.acked:
            return
        self.acked.add(p)
        m=self.m
        if y==0:
            if p in m.requested and self.now<p.born+180*S:
                m.bus(self.h,self.now,p,m.make_status)
        elif m.kind[p]==LOCAL:
            m.reports[p]=self.now
        else:
            m.bridge_count(p,'gateway_ack')

    def down(self,p):
        m=self.m
        if p.topic=='event':
            if self.admit(p):
                n=bytes_on_air(self.mode,'group',16+6+len(extension(m.names[p.sender],op.DOMAINS[self.h]))
                               +(6 if self.mode=='us' else 0))
                self.air_send(0,tuple(self.ids[u] for u in m.old_group[p]),n,self.hear_group,(p,),self.now+5*S)
        elif p in m.originals:
            orig=m.originals[p]
            ref=self.asked.pop(orig,None)
            pending=self.gateway.pending.pop(ref,None)
            if not pending or self.now>=min(pending[0]*S,orig.born+180*S):
                return
            assert pending[3]==p.sender
            n=bytes_on_air(self.mode,'data',20+len(extension(m.names[p.sender],op.DOMAINS[self.h])))
            self.air_send(0,(self.ids[orig.sender],),n,self.hear_notice,(orig,),self.now+5*S)
        elif self.admit(p):
            alias=len(extension(m.names[p.sender],op.DOMAINS[self.h]))+1 if m.kind[p]==OUT else 6
            self.attempt(p,0,self.ids[destination(p)],bytes_on_air(self.mode,'data',16+alias),1)

    def hear_notice(self,y,p):
        self.m.reports[p]=self.now
        self.at(self.now+(200000 if self.mode=='us' else 30000),self.ack_notice,y)

    def ack_notice(self,y):
        self.air_send(y,(),bytes_on_air(self.mode,'ack',0),None,(),self.now+5*S)

    def hear_group(self,y,p):
        if y:
            if self.now-p.born<=60*S:
                self.m.bridge_count(p,'old_heard')
        elif self.admit(p):
            self.m.bus(self.h,self.now,p,self.m.inject)


class Controller(r2.Controller):
    def turn(self,role,now,width):
        # Advance each independent carrier to the same packet cutoff.
        self.m.pump(now-40000)
        return super().turn(role,now,width)

    def send(self,i,radio,up,now,width,sf,ends=None):
        before=self.c['rf_tx'],self.c['retry']
        super().send(i,radio,up,now,width,sf,ends)
        packet=(self.up if up else self.down)[i].packet
        if self.c['rf_tx']==before[0] or packet is None:
            return
        count=0
        for *_,body in packet.items:
            if isinstance(body,op.r.Leg):
                body=body.body
            if self.m.kind.get(self.m.originals.get(body,body)) in (IN,OUT,PAIR):
                count+=1
        if count:
            self.m.counters['gw_forwarded']+=count
            self.m.counters['gw_frames']+=1
            self.m.counters['gw_retry_frames']+=self.c['retry']>before[1]

    def gateway_transfer(self,h,now):
        if h not in self.lan:
            self.lan[h]=r2.Wifi()
            assert self.lib.lc_wifi_init(self.lan[h],WIFI_US,self.tail,5,6)
        # One local transfer. No gateway attempt is regenerated by R2 custody.
        floor=getattr(self,'floor',FIRST)
        assert now>=floor,(now,floor)
        return self.lib.lc_reserve(self.lan[h],floor,now,now+40000)


class Region(base.Trial):
    def install(self):
        super().install()
        pct,plan=self.conversion
        order=rank_users(self.talkers,self.a.seed)
        if plan.startswith('zones'):
            # A municipal cutover moves one complete six-site catchment first.
            order.sort(key=lambda u:self.anchor[u])
        assert len(order)==len(self.residents)==352
        self.new=set(order[:round(pct*len(order)/100)])
        self.baseline_only=plan.endswith('control')
        self.counters=Counter()
        self.legacy=[Air(self,h,sorted(u for u in self.residents-self.new if self.anchor[u]==h),
                         ('us','mediumfast')[h%2]) for h in HUBS]
        self.clock=FIRST
        self.kind={}
        self.old_group={}
        self.sent_group=set()
        self.got={}
        self.reports={}
        self.started=set()
        self.idx={}
        self.requested=set()
        self.scored=set()
        self.opened={}
        # Only native-native conversations enter the existing R2 denominator.
        # Keep every original opener and blocked reply in its own flow counts.
        self.allgroups=self.groups
        self.groups=[]
        self.full_trace=hashlib.sha256()
        ask=random.Random(794636+self.a.seed)
        skip=set()
        for g in self.allgroups:
            a,b=g[0].sender,g[1].sender
            flow=classify(a,b,self.new,self.anchor)
            if flow==NATIVE:
                self.groups.append(g)
            elif self.baseline_only:
                skip.add(g[0])
            self.full_trace.update(str((g[0].born,a,b,tuple(self.replies[p][1] for p in g[:-1]))).encode())
            for p in g:
                peer=destination(p)
                k=classify(p.sender,peer,self.new,self.anchor)
                self.idx[p]=len(self.idx)
                self.kind[p]=k
                self.opened[p]=g[0].born
                if START<=g[0].born<END:
                    self.scored.add(p)
                if ask.randrange(4)==0 and k in (IN,OUT,PAIR):
                    self.requested.add(p)
                if k in (OUT,PAIR):
                    p.targets={self.anchor[peer]:(peer,)}
            if flow==PAIR and plan=='phased' and not enrolled(a,b,self.a.seed,pct):
                # The old carriers still serve this pair. Account for all
                # six planned exchanges as RF load, outside LC delivery totals.
                skip.add(g[0])
                at=g[0].born
                for p in g:
                    if p in self.scored:
                        self.scored.remove(p)
                        self.counters['incumbent']+=1
                    u,v=p.sender,destination(p)
                    self.legacy[self.anchor[u]].background(u,at,True)
                    self.legacy[self.anchor[v]].background(v,at+B//2,False)
                    if p in self.replies:
                        at+=B+self.replies[p][1]
        for posts in self.traffic.values():
            for p in posts:
                if p.topic!='event':
                    continue
                self.idx[p]=len(self.idx)
                h=self.anchor[p.sender]
                members=set().union(*p.targets.values())-{p.sender}
                assert all(self.anchor[u]==h for u in members)
                if START<=p.born<END:
                    self.scored.add(p)
                self.old_group[p]=tuple(sorted(members-self.new))
                p.targets={i:tuple(u for u in us if u in self.new) for i,us in p.targets.items()}
                p.targets={i:us for i,us in p.targets.items() if us}
                if self.baseline_only:
                    if p.sender not in self.new:
                        skip.add(p)
                elif self.old_group[p] and p.sender in self.new:
                    p.targets.setdefault(h,())
                if p in self.scored:
                    self.counters['pubs']+=1
                    self.counters['old_pubs']+=p.sender not in self.new
                    self.counters['old_listeners']+=len(self.old_group[p])
                    self.counters['native_listeners']+=len(members&self.new)
            if skip:
                posts[:]=[p for p in posts if p not in skip]
        self.rf_lan=random.Random(self.a.seed+6244)

    def bridge_count(self,p,k):
        if p in self.scored:
            self.counters[k]+=1

    def pump(self,until):
        assert until>=self.clock
        for a in self.legacy:
            a.advance(until)
        self.clock=until

    def prepare(self,beat):
        if hasattr(self,'legacy'):
            self.pump(self.tick*B)
        super().prepare(beat)

    def arrive(self,p):
        if p in self.idx and p.sender not in self.new:
            self.legacy[self.anchor[p.sender]].at(p.born,self.legacy[self.anchor[p.sender]].originate,p)
            return
        super().arrive(p)
        if self.kind.get(p)==OUT:
            # No native receipt query can confirm a legacy delivery.
            self.local_pending[p.sender].discard(p)

    def bus(self,h,now,p,handler):
        ready=self.router.gateway_transfer(h,now)
        self.bridge_count(p,'handoff')
        if not ready or self.rf_lan.random()<WIFI_LOSS:
            self.bridge_count(p,'bus_failed')
            return
        self.legacy[h].at(ready,handler,h,ready,p)

    def to_legacy(self,h,now,p):
        self.bus(h,now,p,self.emit)

    def emit(self,h,now,p):
        self.legacy[h].down(p)

    def inject(self,h,now,p):
        # This is the gateway's local IP handoff to the live native network.
        # No simulated user uplink at the gateway. All subsequent feeder,
        # ring, return and client opportunities use the normal scheduler.
        if now>=p.expires:
            return
        assert p not in self.generated
        self.generated.add(p)
        p.serial=len(self.generated)
        self.posts.append(p)
        self.ups[p]=now
        kind=t.tr.GROUP if p.topic=='event' else (t.tr.RECEIPT if p in self.originals else t.tr.DATA)
        self.bridge_count(p,'entered')
        self.router.forward(h,now,kind,p.expires,tuple(p.targets),p)

    def make_status(self,h,now,p):
        # Called only after the far handset's ACK crossed the site LAN.
        # Reuse the receipt lane, keeping reports out of native proof counts.
        u=p.sender
        target=self.home[u] if u in self.new else self.anchor[u]
        a=t.b.Post(now,destination(p),p.topic,{target:(u,)},0,p.born+180*S)
        self.originals[a]=p
        self.receipts[p]=a
        self.inject(h,now,a)

    def route(self,p,site,targets,now):
        orig=self.originals.get(p)
        # A native recipient still issues the normal bound receipt. Terminate
        # it at the originating gateway. Only requested notices go over RF.
        if self.kind.get(orig)==IN:
            hub=self.anchor[orig.sender]
            p.targets={hub:(orig.sender,)}
            targets=(hub,)
        return super().route(p,site,targets,now)

    def enqueue_dl(self,d,due,priority):
        # A legacy target terminates at the serving hub instead of using an
        # additional native downlink. Groups keep any native subscribers.
        p=d.post
        if self.kind.get(p) in (OUT,PAIR) or self.kind.get(self.originals.get(p)) in (IN,PAIR):
            h=d.site
            assert h in HUBS
            if p not in self.originals or self.originals[p] in self.requested:
                self.legacy[h].at(due,self.to_legacy,h,due,p)
            return
        if p in self.old_group and d.site in HUBS:
            h=d.site
            if not self.baseline_only and self.old_group[p] and p.sender in self.new and p not in self.sent_group:
                self.sent_group.add(p)
                self.legacy[h].at(due,self.to_legacy,h,due,p)
            if not p.targets[h]:
                return
        if self.conversion[1]=='priority' and not priority and self.kind.get(p)==IN:
            # Existing resident-first rule, confined to initial gateway downlinks.
            priority=0.5
        return super().enqueue_dl(d,due,priority)

    def receive_down(self,d,pri,now,*args):
        p=d.post
        watch=p in self.old_group or p in self.resident_groups
        if watch:
            before=len(p.heard)
        super().receive_down(d,pri,now,*args)
        if watch and START<=p.born<END and now-p.born<=60*S:
            self.counters['native_heard' if p in self.old_group else 'region60']+=len(p.heard)-before


def measure(m,name,seed):
    m.pump(STOP-1)
    ref=base.measure_r2(m,name,seed)
    c=m.counters
    for p in m.scored:
        if p.topic=='event':
            continue
        k=m.kind[p]
        close=m.opened[p]+H
        c[k+'_offered']+=1
        if (p not in m.generated and p not in m.started) or p.born>=close:
            continue
        c[k+'_submitted']+=1
        if k in (IN,NATIVE):
            end=m.done.get(p.serial,close) if p in m.generated else close
        else:
            end=m.got.get(p,close)
        if end<close:
            assert p.born<end
            c[k+'_arrived']+=1
            c[k+'_fast']+=end-p.born<=B
            c[k+'_minute']+=end-p.born<=60*S
        if k in (OUT,NATIVE):
            ack=m.receipts.get(p)
            when=m.done.get(ack.serial,close) if ack else close
        else:
            when=m.reports.get(p,close)
        if p in m.requested:
            c['asked']+=1
            c['notice']+=when<close
            c['notice180']+=when<close and when-p.born<=180*S
        if when<close:
            assert end<when
            c[k+'_verified']+=1
    assert ref['resident_verified']==c['native_verified']
    assert ref['resident_planned']==c['native_offered']
    c['active_links']=sum(bool(a.ids) for a in m.legacy)
    c['gateway_us']=sum(a.tx_by[0] for a in m.legacy)
    c['legacy_us']=sum(a.c['legacy_us'] for a in m.legacy)
    c['max_edge_us']=max(a.c['legacy_us'] for a in m.legacy)
    assert c['old_heard']<=c['old_listeners'] and c['native_heard']<=c['native_listeners']
    assert c['region60']<=ref['heard']
    keys=[k+'_'+s for k in FLOWS for s in ('offered','submitted','arrived','fast','minute','verified')]+FIELDS
    return dict(share=m.conversion[0],plan=m.conversion[1],people=len(m.new),full_trace=m.full_trace.hexdigest(),
                **ref,**{k:c[k] for k in keys})


def run(job):
    seed,level,share,plan,path=job
    with (patch.object(base,'Trial',Region),patch.object(base,'observe',measure),
          patch.object(Region,'conversion',(share,plan),create=True),patch.object(r2,'Controller',Controller),
          patch.dict(r2.PROFILES,{base.PROFILE:0})):
        # The R2 controller selects the 6/5 bank by its existing profile
        # name. Report the actual retention after the override above.
        result=base.run(('home4',level,seed,'hybrid',path))
        result['profile']='tx5-0'
        return result


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--study',action='store_true',help='Rebuild the entire published experiment matrix instead of a selection')
    cli.add_argument('--seeds',type=int,nargs='+',default=r2.SEEDS[:4])
    cli.add_argument('--shares',type=int,nargs='+',default=[10,25,50,75,90,100])
    cli.add_argument('--levels',nargs='+',choices=LEVELS,default=['plus'])
    cli.add_argument('--plans',nargs='+',choices=PLANS,default=PLANS[:2])
    cli.add_argument('--workers',type=int,default=4)
    a=cli.parse_args()
    if (not __debug__ or a.workers<1 or any(x<0 or x>100 for x in a.shares)
            or any(len(set(seq))!=len(seq) for seq in (a.shares,a.levels,a.plans,a.seeds))):
        cli.error("Use assertions, positive workers, unique inputs and adoption in 0..100")
    with tempfile.TemporaryDirectory() as d, Pool(a.workers,maxtasksperchild=5) as pool:
        lib=r2.build(d)
        jobs=[(seed,level,share,plan,lib) for level in a.levels for seed in a.seeds
              for share in a.shares for plan in a.plans if share!=100 or plan=='shared']
        if a.study:
            jobs=[(*case,lib) for case in study_matrix()]
        if not jobs:
            cli.error('The 100% run is shared by all plans. Choose shared.')
        w=None
        for row in pool.imap(run,jobs):
            if w is None:
                w=csv.DictWriter(sys.stdout,list(row),lineterminator='\n')
                w.writeheader()
            w.writerow(row)
            sys.stdout.flush()
