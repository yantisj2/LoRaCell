#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original datasets CC BY 4.0.
"""Offline chat gateway. Replay native leg timings through a contending legacy cell."""
import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from heapq import heappop
from multiprocessing import Pool
import random
import sys
import tempfile
from unittest.mock import patch

from loracell_compat import S,H,START,END,FIRST,STOP,mesh,native,r2,Trial,WIFI_US,MODES
from loracell_gateway import Gateway, Service, Contact, extension, Domain, Client

SEEDS = r2.SEEDS[:8]
FAIL = 2*H


def profile(seed, library):
    """Sample service times at the IP gateway boundary in a matched native run.

    Strip the access leg at the gateway. For LC-originated traffic a native
    notice uses the observed return transit and downlink after ACK upload.
    No usable return sample is scored as a missing notice.
    """
    enq,down,observe = native.Trial.enqueue_dl,native.Trial.receive_down,native.observe
    arrival,heard,legs = {},{},defaultdict(list)
    hubs = native.t.HUBS

    def at_site(m,job,due,priority):
        if job.post.topic == "regional" and job.site in hubs:
            arrival.setdefault((job.post,job.site),due)
        return enq(m,job,due,priority)

    def at_client(m,job,pri,now,*rest):
        p = job.post
        if p.topic != "regional":
            return down(m,job,pri,now,*rest)
        before = set(p.heard)
        down(m,job,pri,now,*rest)
        for u in p.heard-before:
            heard.setdefault((p,u),now)

    def delays(m,name,seed):
        for g in m.groups:
            if not START<=g[0].born<END:
                continue
            close = g[0].born+H
            for p in g:
                if p not in m.generated or p.born>=close:
                    continue
                a,b = m.home[p.sender],next(iter(p.targets))
                if a==b:
                    continue
                receipt = m.receipts.get(p)
                got = m.done.get(p.serial,FAIL+close)
                if a in hubs and p in m.ups:
                    begin = m.ups[p]
                    proof = getattr(receipt,'at_cell',FAIL+close)
                    legs['into'].append((got-begin if got<close else FAIL,
                                         proof-got if got<=proof<close else FAIL))
                if b in hubs:
                    ingress = getattr(p,'at_cell',FAIL+close)
                    ret = FAIL
                    if receipt in m.ups:
                        done = m.done.get(receipt.serial,FAIL+close)
                        if done<close:
                            ret = done-m.ups[receipt]
                    legs['out'].append((ingress-p.born if ingress<close else FAIL,ret))
        for p,users in m.resident_groups.items():
            if not START<=p.born<END or p.topic!='regional':
                continue
            if m.home[p.sender] in hubs and p in m.ups and users:
                legs['group_in'].append(tuple(heard[p,u]-m.ups[p] if (p,u) in heard else FAIL
                                              for u in sorted(users)))
            for hub in sorted(set(p.targets)&set(hubs)):
                legs['group_out'].append(arrival[p,hub]-p.born if (p,hub) in arrival else FAIL)
        return observe(m,name,seed)

    with patch.object(native.Trial,"enqueue_dl",at_site), patch.object(native.Trial,"receive_down",at_client), patch.object(native,"observe",delays):
        ref = native.run(("home4","plus",seed,"hybrid",library))
    with (r2.ROOT/"docs/loracell-outage-seeds.csv").open() as stream:
        old = next((r for r in csv.DictReader(stream) if r["option"]=="hybrid" and
                    r["home"]=="home4" and r["level"]=="plus" and int(r["seed"])==seed),None)
    if old is not None:
        assert old["outcomes"]==ref["outcomes"] and old["resident_trace"]==ref["resident_trace"]
    assert len(legs)==4 and all(legs.values())
    assert all(min(pair)>=0 for k in ('into','out','group_in') for pair in legs[k])
    assert min(legs['group_out'])>=0
    return dict(legs,trace=ref["outcomes"])


LOADS = {"quiet":48, "busy":240, "event":720}
# fraction requesting status, number of separately advertised contacts, naming style
PLANS = {"off":(0,0,"off"),"groups":(0,1,"groups"),"plain":(0,1,"short"),
         "select":(25,1,"short"), "small":(25,1,"short"), "full":(25,1,"long"), "every":(100,1,"short"),
         "pinned":(25,0,"proxy"),"proxy16":(25,16,"proxy"),
         "proxy128":(25,128,"proxy"),"proxy512":(25,512,"proxy")}
USERS=tuple(range(10,34))
HOME=Domain(5,34)
PEOPLE=tuple((Client(HOME,1200+j),1) for j in range(16))
CHANNEL=('legacy-chat','lc-41')
SERVICE='ridge'
ADVERT={'us':116,'mediumfast':96}


def bytes_on_air(mode,kind,count):
    """Estimate the data, group or acknowledgement on a direct legacy hop."""
    if kind=='ack':
        return 8 if mode=='us' else mesh.size(mode,'ack',0)
    if mode=='us':
        # 5 B plaintext metadata, 16 B padded blocks, 6 or 5 B fixed.
        # Group count already includes the sender's display prefix.
        return (5 if kind=='group' else 6)+16*((5+count+15)//16)
    return mesh.size(mode,kind,0)+count-16


@dataclass(frozen=True)
class Job:
    idx: int
    start: int
    kind: str
    user: int
    other: int
    leg: tuple
    pick: int

    @property
    def rated(self):
        return START<=self.start<END


def workload(seed,load,trace):
    # All plans get exactly the same offered events, timings and native samples.
    jobs=[]
    for j,(kind,rate) in enumerate((('local',144),('chatter',24),('background',72),
                                    ('into',load//2),('out',load//2),
                                    ('group_in',load//8),('group_out',load//8))):
        rng=random.Random(8713*seed+j)
        for hour in range(4):
            for _ in range(rate):
                # Half of event traffic arrives during the busiest ten minutes.
                second=(rng.randrange(600,1200) if load>=720 and j>=3 and rng.randrange(2)
                        else rng.randrange(3600))
                now=FIRST+hour*H+second*S+rng.randrange(S)
                user,peer=rng.sample(USERS,2)
                leg=rng.choice(trace[kind]) if kind in trace else ()
                if kind=='group_out':
                    leg=(leg,)
                jobs.append(Job(len(jobs),now,kind,user,peer,tuple(leg),rng.randrange(100)))
    return jobs


class Edge(Trial):
    """One half-duplex gateway and 24 mutually audible legacy users."""
    def __init__(self,mode,seed,plan):
        super().__init__(mode,(len(USERS),0,0,0),'parallel',seed)
        self.fraction,self.directory,self.style=PLANS[plan]
        self.now=FIRST
        self.links=set()
        self.sent=set()
        self.proved=set()
        self.done=set()
        self.history={}
        self.wire={}
        self.aliases={u:u.to_bytes(32,'big') for u in USERS}
        contacts=[Contact(k,u,frozenset(PEOPLE)) for u,k in self.aliases.items()]
        service=Service(SERVICE,mode,HOME,1,CHANNEL,True,frozenset(PEOPLE))
        self.gw=Gateway(service,contacts,256 if plan=="small" else 384)
        self.ad_rng=random.Random(seed+45120)
        self.tickets=Counter()

    def count(self,j,k,n=1):
        if j.rated:
            self.c[k]+=n

    def mark(self,j,k):
        self.count(j,k)
        for sec in (10,60,180):
            if self.now-j.start<=sec*S:
                self.count(j,k+str(sec))

    def text(self,j):
        return 'A'*16

    def user(self,j):
        return PEOPLE[j.idx%len(PEOPLE)]

    def alias(self,j):
        u=self.user(j)[0]
        return '@'+str(u) if self.style=='long' else extension(u,HOME)

    def attempt(self,j,kind,x,y,n,i=1):
        # Legacy users may try again. Gateway emits each new DM or status
        # exactly once. A modem ACK always terminates on its own side.
        if (j.idx,kind) in self.links:
            return
        self.air_send(x,(y,),n,self.received,(j,kind,x),self.now+5*S)
        if x and i<(3 if self.mode=='us' else 5):
            delay=(500+(6*(mesh.air('us',n)//1000)+250))*1000 if self.mode=='us' else (
                4500+2*(mesh.air(self.mode,n)//1000)+56*12)*1000
            self.at(self.now+delay,self.attempt,j,kind,x,y,n,i+1)

    def received(self,y,j,kind,x):
        # Direct deliveries. A fresh client retry can earn a gateway ACK,
        # but it must never inject a second native message.
        self.at(self.now+(200000 if self.mode=='us' else 30000),self.ack,y,x,j,kind)
        if (j.idx,kind) in self.sent:
            self.count(j,'repeated')
            return
        self.sent.add((j.idx,kind))
        if kind=='into':
            self.count(j,'accepted')
            try:
                transfer=self.gw.from_legacy(self.now/S,self.aliases[x],j.idx,self.wire[j.idx])
            except ValueError:
                self.count(j,'ticket_collision')
                return
            except BufferError:
                self.count(j,'limited')
                return
            assert transfer and transfer.target==self.user(j)
            self.history[j.idx]=transfer.ref
            self.wifi_to(j,j.leg[0],self.lc_arrival)
        elif kind=='out':
            self.mark(j,'out_rx')
        elif kind=='notice':
            self.mark(j,'into_notice')
        else:
            self.mark(j,'local_rx')

    def ack(self,x,y,j,kind):
        self.air_send(x,(y,),bytes_on_air(self.mode,'ack',0),self.returned,(j,kind),self.now+5*S)

    def returned(self,y,j,kind):
        if (j.idx,kind) in self.links:
            return
        self.links.add((j.idx,kind))
        if kind=='out' and j.pick<self.fraction:
            self.wifi_to(j,0,self.return_to_sender)
        if kind=='local':
            self.mark(j,'local_proof')
        if kind=='into':
            self.mark(j,'first_ack')
            if j.idx not in self.done:
                self.count(j,'early_ack')

    def wifi_to(self,j,delay,fn):
        if delay>=FAIL or self.now+WIFI_US+delay>=STOP:
            return
        if not self.wifi_drop():
            self.at(self.now+WIFI_US+delay,fn,j)

    def lc_arrival(self,j):
        self.done.add(j.idx)
        self.mark(j,'into_rx')
        if j.pick<self.fraction and j.leg[1]<FAIL:
            self.wifi_to(j,j.leg[1],self.return_to_old)

    def return_to_old(self,j):
        receipt=self.gw.notice(self.now/S,self.history[j.idx],self.user(j),'lc_endpoint')
        if receipt and self.now<=j.start+180*S:
            size=len(receipt.text)+(len(self.alias(j))-len(extension(self.user(j)[0],HOME)))
            self.attempt(j,'notice',0,j.user,bytes_on_air(self.mode,'data',size))

    def return_to_sender(self,j):
        receipt=self.gw.notice(self.now/S,self.history[j.idx],self.aliases[j.user],'legacy_ack')
        if receipt and j.leg[1]<FAIL and self.now+j.leg[1]<=j.start+180*S:
            self.at(self.now+j.leg[1],self.mark,j,'out_notice')

    def legacy_down(self,j):
        try:
            msg=self.gw.from_lc(self.now/S,self.user(j),j.idx,j.user,self.text(j),j.pick<self.fraction)
        except BufferError:
            self.count(j,'limited')
            return
        assert msg.target==self.aliases[j.user]
        self.history[j.idx]=msg.ref
        n=16+(0 if self.style=='proxy' else len(self.alias(j))+1)
        self.attempt(j,'out',0,j.user,bytes_on_air(self.mode,'data',n))

    def group_in(self,g,j):
        try:
            transfer=self.gw.group(self.now/S,'legacy',CHANNEL[0],None,j.idx,self.text(j))
        except BufferError:
            self.count(j,'limited')
            return
        if transfer and not self.wifi_drop():
            self.count(j,'in_heard60',sum(self.now+WIFI_US+delay<=j.start+60*S for delay in j.leg))

    def group_out(self,j):
        try:
            transfer=self.gw.group(self.now/S,'lc',CHANNEL[1],self.user(j),j.idx,self.text(j))
        except BufferError:
            self.count(j,'limited')
            return
        if not transfer:
            return
        n=len(transfer.text)
        if self.style=='long':
            n+=len(self.alias(j))-len(extension(self.user(j)[0],HOME))
        # One post across a shared legacy channel. No recipient ACKs.
        n+=6 if self.mode=='us' else 0
        self.air_send(0,USERS[::4],bytes_on_air(self.mode,'group',n),self.group_heard,(j,),self.now+5*S)

    def group_heard(self,dst,j):
        if self.now<=j.start+60*S:
            self.count(j,'out_heard60')

    def offer(self,j):
        k=j.kind
        self.count(j,k)
        if k=='local':
            self.attempt(j,k,j.user,j.other,bytes_on_air(self.mode,'data',16))
        elif k in ('background','chatter'):
            self.air_send(j.user,(),48 if k=='background' else bytes_on_air(self.mode,'group',22),
                          None,(),self.now+5*S)
        elif k=='group_in':
            self.count(j,'in_listeners',len(j.leg))
            self.air_send(j.user,(0,),bytes_on_air(self.mode,'group',22 if self.mode=='us' else 16),
                          self.group_in,(j,),self.now+5*S)
        elif k=='group_out':
            self.count(j,'out_listeners',len(USERS[::4]))
            self.wifi_to(j,j.leg[0],self.group_out)
        elif k=='into':
            tag=''
            if j.pick<self.fraction:
                tag=f'!{self.tickets[j.user]%100:02}'
                self.tickets[j.user]+=1
            self.count(j,'into_ask',int(bool(tag)))
            self.wire[j.idx]=self.alias(j)+tag+' '+self.text(j)
            n=16+len(tag) if self.style=='proxy' else len(self.wire[j.idx])
            self.attempt(j,k,j.user,0,bytes_on_air(self.mode,'data',n))
        elif k=='out':
            self.count(j,'out_ask',int(j.pick<self.fraction))
            self.wifi_to(j,j.leg[0],self.legacy_down)

    def advertise(self):
        self.air_send(0,(),ADVERT[self.mode],None,(),self.now+5*S)

    def simulate(self,jobs):
        for j in jobs:
            if j.kind in ('into','out') and self.style in ('off','groups'):
                continue
            if j.kind.startswith('group') and self.style=='off':
                continue
            self.at(j.start,self.offer,j)
        for hour in range(4):
            for _ in range(self.directory):
                self.at(FIRST+hour*H+self.ad_rng.randrange(H),self.advertise)
        while self.events:
            self.now,_,fn,args=heappop(self.events)
            if self.now>=STOP:
                break
            fn(*args)
            self.c['history_peak']=max(self.c['history_peak'],len(self.gw.seen))
            self.c['pending_peak']=max(self.c['pending_peak'],len(self.gw.pending))
        self.c['gateway_us']=self.tx_by[0]
        return self.c


KEYS=('local local_proof60 into out into_rx10 into_rx60 into_rx180 out_rx10 out_rx60 out_rx180 '
      'first_ack60 early_ack into_ask out_ask into_notice10 into_notice60 into_notice180 '
      'out_notice10 out_notice60 out_notice180 group_in group_out in_listeners out_listeners '
      'in_heard60 out_heard60 limited ticket_collision repeated history_peak pending_peak '
      'gateway_us legacy_us legacy_frames edge_expired collisions wifi_frames wifi_loss').split()


def sweep(seed,trace):
    for load,rate in LOADS.items():
        jobs=workload(seed,rate,trace)
        for mode in MODES:
            for plan in PLANS:
                c=Edge(mode,seed,plan).simulate(jobs)
                yield dict(seed=seed,mode=mode,load=load,plan=plan,native=trace['trace'],
                           **{k:c[k] for k in KEYS},license='CC BY 4.0, Jonathan Yantis')


def run(job):
    seed,lib=job
    return list(sweep(seed,profile(seed,lib)))


def summarize(rows):
    buckets=defaultdict(list)
    traces={}
    for r in rows:
        key=r['mode'],r['load'],r['plan']
        assert traces.setdefault(r['seed'],r['native'])==r['native']
        assert r['local']==288 and r['local_proof60']<=r['local']
        assert r['history_peak']<=(256 if key[-1]=='small' else 384)
        assert r['pending_peak']<=64 and not r['ticket_collision']
        for side in ('into','out'):
            assert r[side]==(0 if r['plan'] in ('off','groups') else LOADS[r['load']])
            for suffix in (10,60,180):
                assert r[side+'_notice'+str(suffix)]<=min(r[side+'_ask'],r[side+'_rx'+str(suffix)])
            for item in ('_rx','_notice'):
                assert r[side+item+'10']<=r[side+item+'60']<=r[side+item+'180']<=r[side]
        for side in ('in','out'):
            assert r[side+'_heard60']<=r[side+'_listeners']
        buckets[key].append(r)
    for (mode,load,plan),group in buckets.items():
        n=len(group)
        assert n==len({r['seed'] for r in group})==len(traces)
        t={k:(max if k.endswith('_peak') else sum)(r[k] for r in group) for k in KEYS}

        def pct(key,den):
            return round(100*t[key]/t[den],3) if t[den] else ''

        total=t['into']+t['out']
        yield dict(mode=mode,load=load,plan=plan,seeds=n,hours=n*2,dms_h=total/(2*n),
                   groups_h=(t['group_in']+t['group_out'])/(2*n),
                   edge_tx_s_h=round(t['gateway_us']/(4*n*S),3),
                   legacy_tx_s_h=round(t['legacy_us']/(4*n*S),3),
                   legacy_ack60_pct=pct('first_ack60','into'),resident60_pct=pct('local_proof60','local'),
                   **{side+'_'+item+str(sec)+'_pct':pct(side+'_'+item+str(sec),side+('_ask' if item=='notice' else ''))
                      for side in ('into','out') for item in ('rx','notice') for sec in (10,60,180)},
                   in_group_pct=pct('in_heard60','in_listeners'),out_group_pct=pct('out_heard60','out_listeners'),
                   **t,license=group[0]['license'])


def write(stream,rows):
    writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


def read(path):
    with open(path) as f:
        return [{k:int(v) if k in KEYS or k=='seed' else v for k,v in row.items()}
                for row in csv.DictReader(f)]


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--seeds',type=int,nargs='+',default=SEEDS)
    cli.add_argument('--workers',type=int,default=1)
    cli.add_argument('--per-seed')
    cli.add_argument('--summarize')
    a=cli.parse_args()
    if not __debug__ or a.workers<1 or len(set(a.seeds))!=len(a.seeds):
        cli.error("Use unique seeds, positive workers and enable assertions")
    if a.summarize:
        rows=read(a.summarize)
    else:
        with tempfile.TemporaryDirectory() as d, Pool(a.workers) as pool:
            lib=r2.build(d)
            rows=[r for group in pool.map(run,[(s,lib) for s in a.seeds]) for r in group]
    totals=list(summarize(rows))
    if a.per_seed:
        with open(a.per_seed,'w',newline='') as f:
            write(f,rows)
    write(sys.stdout,totals)


if __name__=='__main__':
    main()
