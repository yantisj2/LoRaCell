#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Four peered 9-bit networks. Fixed authorized DM paths, no WAN or geography lookup."""
import argparse
from collections import OrderedDict, deque
from contextlib import nullcontext
import csv
from dataclasses import dataclass, replace
import hashlib
from multiprocessing import Pool
from pathlib import Path
import sys
from unittest.mock import patch

import loracell_peering as p
from loracell_peering import rec, shared, lc, t, d, B, H, S, START, END

PREFIX=(p.HOST,263,511,p.HOME)
SITES=p.SITES
HOME=3
OUT=START+H+15*60*S
HEAL=OUT+15*60*S
STABLE=12*B
FRESH=(61374,61378,61388,61393,61395,61404,61413,61428)


def network(site):
    return PREFIX[t.PARENT[site]]


@dataclass(frozen=True)
class Scenario:
    graph:str='ring'
    mode:str='healthy'
    cap:int=4
    transit:bool=True
    duration:int=15
    detection:int=6
    prefer_local:bool=False
    resident_dl:bool=False
    suspend:bool=False
    replay:bool=False

    def broken(self,x,y,now):
        if self.mode=='healthy' or not OUT<=now<OUT+self.duration*60*S:
            return False
        return (x in t.HUBS and y in t.HUBS and HOME in (x,y)
                and (0 in (x,y) or self.mode=='partition'))

    def alternate(self,now):
        return (self.mode in ('new','repair') and
                OUT+self.detection*B<=now<OUT+self.duration*60*S+STABLE)

    def path(self,host,alternate=False):
        if host not in (0,1,2):
            raise ValueError(host)
        if self.graph=='mesh':
            path=(0,2,3) if alternate and host==0 else (host,3)
        elif self.graph=='ring':
            path=((0,1,2,3),(1,2,3),(2,3))[host] if alternate else ((0,3),(1,0,3),(2,3))[host]
        else:
            raise ValueError(self.graph)
        return path if self.transit or len(path)==2 else ()


CASES={
    'closed':Scenario(cap=0),
    'mesh-closed':Scenario(graph='mesh',cap=0),
    'outage':Scenario(mode='partition',duration=75),
    'direct':Scenario(graph='mesh'),
    'deny':Scenario(transit=False),
    'transit':Scenario(),
    'wait':Scenario(mode='wait'),
    'new':Scenario(mode='new'),
    'repair':Scenario(mode='repair'),
    'partition':Scenario(mode='partition'),
    'single':Scenario(mode='repair',cap=1),
    'two':Scenario(mode='repair',cap=2),
    'dense':Scenario(mode='repair',cap=8),
    'mesh-fail':Scenario(graph='mesh',mode='repair'),
    'protect':Scenario(mode='repair',prefer_local=True),
    'suspend':Scenario(mode='partition',duration=75,suspend=True),
    'steady':Scenario(mode='repair',duration=75),
    'replay':Scenario(mode='repair',replay=True),
    'replay-two':Scenario(mode='repair',cap=2,replay=True),
    'replay-closed':Scenario(cap=0,replay=True),
    'direct-one':Scenario(graph='mesh',cap=1),
    'mesh-fail-one':Scenario(graph='mesh',mode='repair',cap=1),
    'transit-one':Scenario(cap=1),
    'new-one':Scenario(mode='new',cap=1),
    'steady-one':Scenario(mode='repair',cap=1,duration=75),
    'partition-one':Scenario(mode='partition',cap=1),
    'downlink-one':Scenario(mode='repair',cap=1,resident_dl=True),
    'downlink-two':Scenario(mode='repair',cap=2,resident_dl=True),
    'downlink-four':Scenario(mode='repair',resident_dl=True),
}


@dataclass(frozen=True)
class Leg:
    # Model-local representation of a preinstalled route handle. Cost is
    # within the 48-byte routed object. No vector is serialized on the air.
    body:object
    path:tuple
    pos:int
    switches:int=0


def repaired(leg,scenario):
    """Explicitly agreed repairs for one lost undirected border. Fail closed."""
    if not scenario.transit or leg.switches or scenario.mode!='repair':
        return None
    x,y=leg.path[leg.pos:leg.pos+2]
    if {x,y}!={0,3}:
        return None
    path=scenario.path(0 if x==0 else leg.path[-1],True)
    if x==3:
        path=path[::-1]
    if not path or path[0]!=x or path[-1]!=leg.path[-1]:
        return None
    # At most one repair, with at most four actual border hops including
    # the original first hop of a spoke message at the failed gateway.
    assert leg.pos+len(path)-1<=4
    return Leg(leg.body,path,0,1)


def prefer_local(q,now,cut,c):
    """Yield a feeder turn to ready resident traffic for at most 30 s."""
    data=q.queue[t.tr.DATA]
    visitors=getattr(q,'visitors',None)
    if not visitors or not data or data[0][0]>cut:
        return rec.pack(q,now,cut,c)
    held=[]
    visible=deque()
    for item in data:
        if item[-1] in visitors and item[0]<=cut and now-item[0]<3*B and now<item[2]:
            held.append(item)
        else:
            visible.append(item)
    if not held or not (q.fast or any(queue and queue[0][0]<=cut and queue[0][2]>now
                                      for queue in (visible,*q.queue[1:]))):
        return rec.pack(q,now,cut,c)
    q.queue[t.tr.DATA]=visible
    try:
        c['yielded']+=len(held)
        return rec.pack(q,now,cut,c)
    finally:
        visible.extendleft(reversed(held))


class RegionalRouter(shared.Ledger):
    def __init__(self,m):
        super().__init__(m)
        self.seen=[OrderedDict() for _ in t.HUBS]
        self.repaired=False

    def forward(self,site,now,kind,expiry,targets,body):
        if isinstance(body,Leg):
            raise AssertionError('transit must use the authorized next hop')
        if (site not in t.HUBS or not any(network(site)!=network(dst) for dst in targets)):
            return super().forward(site,now,kind,expiry,targets,body)
        assert kind in (t.tr.DATA,t.tr.RECEIPT) and len(targets)==1
        dst=t.PARENT[targets[0]]
        assert HOME in (site,dst)
        host=site if dst==HOME else dst
        u=body.sender if body.sender in self.m.guests else next(iter(body.targets.values()))[0]
        assert p.identify(self.m.guest_bindings[u],PREFIX[host])[0]==PREFIX[HOME]
        assert t.PARENT[self.m.home[u]]==host
        s=self.m.scenario
        path=s.path(host,s.alternate(now))
        if not path:
            self.c['policy_denied']+=1
            return
        if site==HOME:
            path=path[::-1]
        assert path[0]==site and path[-1]==dst
        self.c['paths']+=1
        self.c['via']+=len(path)>2
        self.c['alternate']+=s.alternate(now) and len(path)>2
        self.stage_leg(now,kind,expiry,targets,Leg(body,path,0))

    def stage_leg(self,now,kind,expiry,targets,leg):
        if now>=min(expiry,self.end):
            self.c['stale']+=1
            return
        x,y=leg.path[leg.pos:leg.pos+2]
        assert (x,y) in self.routes and len(set(leg.path))==len(leg.path)
        assert self.m.scenario.transit or len(leg.path)==2
        self.routes[x,y].put((now,kind,expiry,targets,leg),self.c)

    def deliver(self,item,up,i,now):
        x,y=self.edges[i]
        if not up:
            x,y=y,x
        if network(x)==network(y):
            return super().deliver(item,up,i,now)
        _,kind,expiry,targets,leg=item
        assert isinstance(leg,Leg) and leg.path[leg.pos:leg.pos+2]==(x,y)
        assert kind in (t.tr.DATA,t.tr.RECEIPT)
        self.c['crossed']+=1
        if now>=expiry:
            self.c['stale']+=1
            return
        if leg.pos+2<len(leg.path):
            self.stage_leg(now,kind,expiry,targets,replace(leg,pos=leg.pos+1))
            return
        assert t.PARENT[targets[0]]==y
        # Do not assume a lost hop ACK means the first copy failed. Deduplicate
        # only after reception, by stable logical ID at the destination border.
        cache=self.seen[y]
        key=leg.body.serial
        if key in cache:
            self.c['duplicates']+=1
            return
        if len(cache)>=4096:
            for serial in [k for k,v in cache.items() if v<=now]:
                del cache[serial]
        if len(cache)>=4096:
            self.c['cache_full']+=1
            return
        cache[key]=expiry
        self.c['cache_peak']=max(self.c['cache_peak'],len(cache))
        super().forward(y,now,kind,expiry,targets,leg.body)

    def reroute(self,now):
        # Move waiting items. Copy *all* unconfirmed custody objects, without
        # looking at receiver state. Keep original custody until acknowledged.
        for edge in ((0,3),(3,0)):
            q=self.routes[edge]
            assert not q.fast
            for queue in q.queue:
                for _ in range(len(queue)):
                    item=queue.popleft()
                    ready,kind,expiry,targets,leg=item
                    other=repaired(leg,self.m.scenario)
                    if other is None:
                        queue.append(item)
                        continue
                    q.n-=1
                    self.c['moved']+=1
                    self.stage_leg(max(ready,now),kind,expiry,targets,other)
            for parcel in q.custody.pending.values():
                for ready,kind,expiry,targets,leg in parcel.items:
                    other=repaired(leg,self.m.scenario)
                    if other:
                        self.c['cloned']+=1
                        self.stage_leg(max(ready,now),kind,expiry,targets,other)

    def send(self,i,radio,up,now,width,sf,ends=None):
        x,y=self.edges[i]
        s=self.m.scenario
        dead=s.broken(x,y,now)
        if dead:
            # Keep a failed link's reservations. After detection, let only
            # one attempt per minute in each direction test the old path.
            if now>=OUT+s.detection*B:
                key=('last',i,up)
                if now-self.c[key]<6*B:
                    return
                self.c[key]=now
            self.a=self.config[100]
        before=self.c['up_us']+self.c['hub_us']
        super().send(i,radio,up,now,width,sf,ends)
        if network(x)!=network(y):
            cost=self.c['up_us']+self.c['hub_us']-before
            self.c['border_us']+=cost
            if dead:
                self.c['failed_tx']+=int(cost>0)


class GapSet(dict):
    """Keep first-observed order for distinct downlink jobs with one DM ID.

    Both the normal uplink and the bitmap scheduler sort requests by serial.
    When a reopened copy ties with an earlier job, a Python set breaks the
    tie by memory address. A dict retains the order the grants were decoded.
    """
    def add(self,job):
        self[job]=None

    def discard(self,job):
        self.pop(job,None)

    def difference_update(self,jobs):
        for job in jobs:
            self.discard(job)


class Region(p.Region):
    scenario=Scenario()

    def install(self):
        super().install()
        for requests in self.request:
            assert not requests
            requests.default_factory=GapSet
        if self.scenario.prefer_local or self.scenario.resident_dl:
            self.visitor_posts={post for posts in self.pairings for post in posts}
        if self.scenario.prefer_local:
            for (x,y),q in self.router.routes.items():
                if network(x)==network(y):
                    q.visitors=self.visitor_posts
        self.openers={posts[0] for posts in self.pairings}
        for u,rank in self.guests.items():
            self.guest_bindings[u]=p.address(p.HOME,1024+16*SITES.index(self.home[u])+rank)

    def enqueue_dl(self,d,due,priority):
        # Only first deliveries of visiting DMs wait behind ready domestic
        # work. Preserve all receipt, urgent, resend and gap priorities.
        if self.scenario.resident_dl and priority==0 and d.post in self.visitor_posts:
            priority=0.5
        return super().enqueue_dl(d,due,priority)

    def prepare(self,beat):
        now=self.tick*B
        if self.scenario.suspend and OUT+self.scenario.detection*B<=now<OUT+self.scenario.duration*60*S+STABLE:
            # Reject new openers while isolated. They stay in the scored
            # workload, including the follow-ups they can no longer cause.
            self.traffic[self.tick]=[p for p in self.traffic[self.tick] if p not in self.openers]
        if self.scenario.mode=='repair' and not self.router.repaired and self.scenario.alternate(now):
            self.router.reroute(now)
            self.router.repaired=True
        super().prepare(beat)


EXTRA='paths via alternate stale cache_full cache_peak moved cloned duplicates failed_tx policy_denied'.split()
STAGES='blocked dm_source dm_link dm_receiver receipt_source receipt_link receipt_receiver'.split()


def extra(m,c):
    h=hashlib.sha256()
    for posts in m.pairings:
        opener=posts[0]
        if not START<=opener.born<END:
            continue
        close=opener.born+H
        u=opener.sender if opener.sender in m.guests else posts[1].sender
        host=t.PARENT[m.home[u]]
        h.update(str((opener.born,opener.sender,opener.targets,tuple(m.replies[p][1] for p in posts[:-1]))).encode())
        # Fixed failure cohort: every dialog opening in the same 15 minutes,
        # by host, whether it succeeds, stalls or spans restoration.
        tags=['host'+str(host)]
        if OUT<=opener.born<HEAL:
            tags.append('window')
            if host==0 or (host==1 and m.scenario.graph=='ring'):
                tags.append('exposed')
        if OUT<=opener.born<HEAL and (host==0 or (host==1 and m.scenario.graph=='ring') or
                                      m.scenario.mode=='partition'):
            tags_open=['opening']
            if host==0:
                tags_open.append('first')
            for tag in tags_open:
                c[tag+'_n']+=1
                got=m.done.get(opener.serial,close)
                c[tag+'_minute']+=got-opener.born<=60*S
                ack=m.receipts.get(opener)
                proof=m.done.get(ack.serial,close) if ack else close
                c[tag+'_verified']+=proof<close
                c[tag+'_proof180']+=proof-opener.born<=180*S
        for obj in posts:
            issued=obj in m.generated and obj.born<close
            got=issued and m.done.get(obj.serial,close)<close
            ack=m.receipts.get(obj)
            ok=got and ack and m.done.get(ack.serial,close)<close
            for tag in tags:
                c[tag+'_n']+=1
                c[tag+'_verified']+=int(bool(ok))
                c[tag+'_minute']+=int(bool(got and m.done[obj.serial]-obj.born<=60*S))
            if not issued:
                c['blocked']+=1
            elif not ok:
                name='receipt' if got else 'dm'
                o=ack if got else obj
                stage=('source' if m.ups.get(o,close)>=close else
                       'link' if getattr(o,'at_cell',close)>=close else 'receiver')
                c[name+'_'+stage]+=1
    assert sum(c[k] for k in STAGES)==c['guest_planned']-c['guest_verified']
    for key in EXTRA:
        c[key]=m.router.c[key]
    assert not c['cache_full'] and not c['policy_denied']
    return h.hexdigest()


COLUMNS=p.FIELDS+EXTRA+STAGES+[tag+'_'+k for tag in ('host0','host1','host2','exposed','window')
                             for k in ('n','verified','minute')]


COLUMNS+=[tag+'_'+k for tag in ('opening','first') for k in ('n','verified','minute','proof180')]


BY_NETWORK='resident_planned resident_10 resident_60 resident_verified listeners heard native_samples native_landed alarms alarms_done'.split()


def local_results(m,result):
    """Disaggregate a repeat run by operator. Every resident DM stays local."""
    by={prefix:dict.fromkeys(BY_NETWORK,0) for prefix in PREFIX}
    def operator(u):
        return network(m.home[u])
    for posts in m.groups:
        start=posts[0].born
        if not START<=start<END:
            continue
        close=start+H
        prefix=operator(posts[0].sender)
        c=by[prefix]
        for post in posts:
            assert operator(post.sender)==prefix
            c['resident_planned']+=1
            if post not in m.generated or post.born>=close:
                continue
            arrival=m.done.get(post.serial,close)
            if arrival<close:
                c['resident_10']+=arrival-post.born<=10*S
                c['resident_60']+=arrival-post.born<=60*S
                c['resident_verified']+=m.done.get(m.receipts[post].serial,close)<close
    for post,subscribers in m.resident_groups.items():
        if START<=post.born<END:
            for u in subscribers:
                c=by[operator(u)]
                c['listeners']+=1
                c['heard']+=u in post.heard
    for u,born in m.issued:
        if START<=born<END and u not in m.guests:
            c=by[operator(u)]
            c['native_samples']+=1
            c['native_landed']+=(u,born) in m.landed
    for post in m.alarms:
        if START<=post.born<END:
            c=by[operator(post.sender)]
            c['alarms']+=1
            c['alarms_done']+=m.alarm_done.get(post,post.expires)<post.expires
    assert all(sum(c[key] for c in by.values())==result[key] for key in BY_NETWORK)
    keys=('case','radios','seed','admitted','resident_trace')
    return [dict(**{k:result[k] for k in keys},prefix=prefix,**c,license=result['license'])
            for prefix,c in by.items()]


def simulate(args):
    name,plan,seed=args
    s=CASES[name]
    sites=tuple(i for i in SITES if s.path(t.PARENT[i]))
    spec=replace(shared.PLANS[plan],gather=True)
    with patch.object(p,'network',network),patch.object(p,'SITES',sites), \
         patch.object(shared,'GRAPHS',tuple(t.ROUNDS)),patch.object(shared,'Ledger',RegionalRouter), \
         patch.object(Region,'scenario',s),patch.object(Region,'pact',p.Policy(s.cap)), \
         patch.object(shared,'Packed',Region),patch.dict(shared.PLANS,{plan:spec}), \
         patch.object(Region,'recovery_config',rec.POLICIES['resend' if s.replay else 'mask']), \
         patch.object(rec.Queue,'next_packet',prefer_local if s.prefer_local else rec.pack), \
         patch.dict(t.LOADS,rec.dl.LEVELS), \
         patch.object(lc.load,'demand',d.demand):
        m=shared.run_model(plan,s.graph,'plus',seed)
        c,sig=p.score(m)
        visitors=extra(m,c)
        result=dict(case=name,graph=s.graph,radios=m.test.boards,seed=seed,hours=2,
                    population='study' if seed in rec.MATCHED else 'fresh' if seed in FRESH else 'custom',
                    requested=0 if not s.cap else 48 if s.cap<=4 else 96,admitted=len(m.guests),
                    **{k:c[k] for k in COLUMNS},resident_trace=sig,guest_trace=visitors,
                    license='CC BY 4.0, Jonathan Yantis')
    return result,local_results(m,result)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--cases',nargs='+',choices=CASES,default=list(CASES))
    cli.add_argument('--seeds',nargs='+',type=int,default=rec.MATCHED+FRESH)
    cli.add_argument('--operator-file',type=Path,help='Also write resident service by operator')
    cli.add_argument('--plans',nargs='+',choices=('range','range4'),default=['range','range4'])
    cli.add_argument('--workers',type=int,default=1)
    a=cli.parse_args()
    if not __debug__ or a.workers<1 or any(len(set(seq))!=len(seq) for seq in (a.seeds,a.plans,a.cases)):
        cli.error('Enable assertions, use positive workers and distinct seeds, plans and cases')
    cases=[(n,plan,seed) for seed in a.seeds for plan in a.plans for n in a.cases]
    writer=None
    operator_writer=None
    output=a.operator_file.open('w',newline='') if a.operator_file else nullcontext()
    with output as stream,Pool(a.workers,maxtasksperchild=5) as pool:
        for result,local in pool.imap(simulate,cases):
            if stream is not None:
                if operator_writer is None:
                    operator_writer=csv.DictWriter(stream,fieldnames=list(local[0]),lineterminator='\n')
                    operator_writer.writeheader()
                operator_writer.writerows(local)
            if writer is None:
                writer=csv.DictWriter(sys.stdout,fieldnames=list(result),lineterminator='\n')
                writer.writeheader()
            writer.writerow(result)


if __name__=='__main__':
    main()
