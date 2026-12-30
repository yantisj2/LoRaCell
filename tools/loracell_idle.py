#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Paired home-extender control schedules on the 24-site regional model."""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from multiprocessing import Pool
import random
import sys
from unittest.mock import patch

import loracell_operator as op
from loracell_operator import B, H, S, START, END, LEAVES, lc, t
from loracell_fallback import MAP

rf=t.tr.rf
baseline=op.measure


@dataclass(frozen=True)
class Schedule:
    grant:int=1                 # idle cadence in ten-second beats
    rescue:int=1                # independent additional weak-alarm permission
    hold:int=9                  # extend after received private work
    labels:bool=False
    protect:bool=False          # keep rescue for the lowest estimated margins
    joint:bool=False            # one SF10 signed grant for supported homes
    independent:bool=False      # fixed rescue cadence unrelated to chat
    quiet:bool=False            # low ordinary DM demand in homes only
    short_status:bool=False     # same link context as the packed data path

    def __post_init__(self):
        if self.grant not in (1,2,3,6) or self.rescue not in (1,2,3,6) or self.hold<0:
            raise ValueError('invalid home cadence')


PLANS={
    'base':Schedule(),
    'labels':Schedule(labels=True),
    'grant30':Schedule(3,1),
    'map30':Schedule(1,3),
    'standby20':Schedule(2,2),
    'standby30':Schedule(3,3),
    'standby60':Schedule(6,6),
    'short30':Schedule(3,3,3),
    'long30':Schedule(3,3,18),
    'protected30':Schedule(3,3,9,True,True),
    'rescue20':Schedule(1,2,9,True,False,independent=True),
    'rescue30':Schedule(1,3,9,True,False,independent=True),
    'safe30':Schedule(1,3,9,True,True,independent=True),
    'joint10':Schedule(1,1,9,True,joint=True),
    'joint30':Schedule(3,3,9,True,joint=True),
    'joint20':Schedule(2,2,9,True,joint=True),
    'guard10':Schedule(1,3,9,True,True),
    'status24':Schedule(short_status=True),
}
for key in ('base','map30','standby30','standby60','short30','joint10','joint30','guard10','safe30','status24'):
    PLANS['quiet-'+key]=op.replace(PLANS[key],quiet=True)
SEEDS=op.SEEDS
CASES=('home3','home4')


def label_bytes(n):
    """2-bit roster indices inside a particular authenticated home template."""
    if n<0:
        raise ValueError('selector count')
    return (n+3)//4


def standby(s,tick,hot,required,margin):
    """A quiet cell cannot anticipate a client's unsent message or alarm."""
    grant=hot or required or tick%s.grant==0
    rescue=(hot and not s.independent) or tick%s.rescue==0 or (s.protect and margin<0)
    return grant,rescue


def link_airtime(sf,size):
    # Called only within a link send. Data batches cannot be 52 B.
    return rf(sf,24 if size==52 else size)


class LinkLedger(op.Router):
    def send(self,i,radio,up,now,width,sf,ends=None):
        before=self.c['rf_tx']
        short=self.m.schedule.short_status
        if short:
            with patch.object(t.tr,'rf',link_airtime):
                super().send(i,radio,up,now,width,sf,ends)
        else:
            super().send(i,radio,up,now,width,sf,ends)
        if before==self.c['rf_tx']:
            return
        q=(self.up if up else self.down)[i]
        if q.packet is not None:
            assert q.packet.size!=52
        else:
            # Keep every report attempt. Strip the 28-byte fixed IP/UDP
            # context on the empty status path in the status24 runs only.
            for scope in ('network', 'leaf' if ends[0][0] in LEAVES else 'other'):
                self.c[scope+'_status_count']+=1
                self.c[scope+'_status_us']+=rf(sf,24 if short else 52)
                self.c[scope+'_short_us']+=rf(sf,24)


class Home(op.Operator):
    schedule=Schedule()

    def install(self):
        super().install()
        assert not self.guests and self.period==6
        if self.schedule.quiet:
            # Thin whole home conversations only. A missing reply is never
            # independently sampled. Keep background network service intact.
            rng=random.Random(3917221+self.a.seed)
            skip={g[0] for g in self.groups if any(self.home[o.sender] in LEAVES for o in g[:2])
                  and rng.randrange(8)!=0}
            self.groups=[g for g in self.groups if g[0] not in skip]
            for tick,posts in self.traffic.items():
                self.traffic[tick]=[o for o in posts if o not in skip]
        self.expiry={i:-1 for i in LEAVES}
        self.margin={i:min(self.radio.estimate[u] for u in self.authorized[i]) for i in LEAVES}
        self.cost=Counter()
        self.warm=set()
        self.silent=set()
        self.repeat=set()
        self.in_map=False
        self.exposed={}
        self.group_time_home={}
        self.alarm_sites={i for i in self.support if i in LEAVES}
        self.control_beats=Counter()
        self.merged_sites=set()
        if self.schedule.joint:
            # The primary QK observation is unchanged. Only the subsequent
            # current-grant PHY changes. The same single grant serves alarm
            # permission and ordinary access on a scheduled compact beat.
            schedule=self.radio.can_schedule
            def can_schedule(u):
                if self.home[u] not in self.merged_sites:
                    return schedule(u)
                rates=self.frame['grant_sf']
                old=rates['SR']
                rates['SR']=10
                try:
                    return schedule(u)
                finally:
                    rates['SR']=old
            self.radio.can_schedule=can_schedule
        for i in LEAVES:
            assert 3<=len(self.talkers[i])<=4
            assert (i in self.alarm_sites)==(self.margin[i]<6)

    def activate_site(self,i):
        if i in self.expiry:
            self.expiry[i]=self.tick+self.schedule.hold

    def route(self,obj,site,targets,now):
        # Received at the tower. No activation from the simulator's future
        # offer queue, the client's FIFO or an undecoded uplink.
        if obj.topic in lc.sb.PRIVATE:
            self.activate_site(site)
        return super().route(obj,site,targets,now)

    def enqueue_dl(self,job,due,priority):
        if (job.post.topic in lc.sb.PRIVATE and not job.copies and
                not getattr(job,'optional',False) and not getattr(job,'reopened',False)):
            self.activate_site(job.site)
        return super().enqueue_dl(job,due,priority)

    def prepare(self,beat):
        self.merged_sites.clear()
        self.warm={i for i,end in self.expiry.items() if self.tick<=end}
        self.cost['warm']+=len(self.warm)
        self.silent.clear()
        self.repeat.clear()
        super().prepare(beat)
        assert not (self.warm & self.silent)
        if self.tick%6==0:
            assert not self.silent and self.repeat==self.alarm_sites
        for i in self.silent:
            # The underlying shadow process advances even on a skipped beat.
            # No stale decode can authorize work on that beat.
            for u in self.talkers[i]:
                self.online.discard(u)
                self.rx_only.discard(u)
                self.heard[u]=False
                self.seen[u]=self.tick
        self.cost['silent']+=len(self.silent)

    def required(self,i):
        # Indexed access is maintained even while chat is quiet. Neither the
        # sensor's pending reading nor a client's NACK is known at the tower.
        if self.winners[i] or self.hist[i][-1]:
            return True
        if any(u in self.primary for u in self.talkers[i]):
            return True
        row=t.b.ROWS.get((self.tick-9)%18)
        if row is not None and self.users[i][row*t.b.PRIMARY['SR']] in self.enrolled:
            return True
        now=self.tick*B
        # Only jobs already in the tower at the boundary can pull a grant
        # forward. Old optional retries may wait for the next opportunity.
        for q,idx in ((self.dl[i],0),(self.scheduled[i],1),(self.robust_dl[i],1)):
            if any(x[idx]<=now<x[-1].post.expires and not getattr(x[-1],'optional',False)
                   for x in q):
                return True
        return False

    def tx(self,i,us,key):
        if i in self.expiry:
            if key=='grant':
                give,repeat=standby(self.schedule,self.tick,i in self.warm,
                                     self.required(i),self.margin[i])
                if repeat and i in self.alarm_sites:
                    self.repeat.add(i)
                if not give:
                    assert not self.winners[i] and self.tick%6
                    self.silent.add(i)
                    self.depth[i]=4
                    return
                self.control_beats[i]+=1
                if self.schedule.joint and self.tick%6 and i in self.alarm_sites:
                    self.merged_sites.add(i)
                    self.repeat.discard(i)
                    rates=self.frame['grant_sf']
                    before=self.stats['grant_us']
                    old=rates['SR']
                    rates['SR']=10
                    try:
                        super().tx(i,us,key)
                    finally:
                        rates['SR']=old
                    cost=self.stats['grant_us']-before
                    # Borrow only the unused LR control budget in this SR/MR
                    # topology. Neither the first wave nor a guard moves.
                    reserved=self.frame['grant_budget_us']
                    assert 0<cost==rf(10,self.sizes[i])<=400000
                    assert cost<=reserved['SR']+reserved['LR']
                    assert 460000+3*90000+reserved['MR']+cost<=self.frame['start_us']
                    return
            elif key=='down':
                assert i not in self.silent
            elif key=='mgmt' and self.in_map:
                assert i in self.repeat and us==MAP
                self.cost['rescue_us']+=us
        super().tx(i,us,key)

    def grant(self,role,history,winners,packed):
        size,depth=super().grant(role,history,winners,packed)
        if self.schedule.labels and self.current_site in self.expiry and self.tick%6:
            # Retain the original 111-byte base including signature, tag,
            # counts, paging and assignments. Never trim extra history.
            n=winners+(sum(list(history)[-depth:]) if depth else 0)
            reduced=111+label_bytes(n)
            assert role=='SR' and packed and reduced<=size
            self.cost['label_bytes']+=size-reduced
            size=reduced
        return size,depth

    def hears(self,u):
        return self.home[u] not in self.silent and super().hears(u)

    def receives(self,u):
        return self.home[u] not in self.silent and super().receives(u)

    def send_down(self,i,*args,**opts):
        if i not in self.silent:
            return super().send_down(i,*args,**opts)

    def wave(self,i,*args):
        if i not in self.silent:
            return super().wave(i,*args)

    def repeat_map(self,role,start,second=False):
        if role!='SR':
            return super().repeat_map(role,start,second)
        # This affects actual fallback opportunities as well as airtime.
        # Keep the full packet, explicit timing gate and all alarm slots.
        # Do not draw a second decode for the combined packet. For a weak
        # user missing QK, the inherited RX-only recheck conservatively uses
        # the SF9 threshold. It may authorize only its existing alarm train.
        for i in self.merged_sites:
            for obj in self.late.get((role,i),()):
                u=obj.sender
                if (u in self.rx_only and u not in self.forced and self.cached[u]==i
                        and obj in self.source[u] and start+MAP+90000<obj.expires):
                    self.source[u].remove(obj)
                    self.one_shot.add(obj)
                    self.pending_pool[role,i].append(obj)
        old=self.sites[role]
        self.sites[role]=[i for i in old if i not in self.expiry or i in self.repeat]
        self.in_map=True
        try:
            return super().repeat_map(role,start,second)
        finally:
            self.in_map=False
            self.sites[role]=old

    def receive_down(self,job,pri,now,*args):
        o=job.post
        watch=o.topic=='regional' and job.site in self.expiry and START<=o.born<END
        if watch:
            before=o.heard.copy()
        super().receive_down(job,pri,now,*args)
        if watch:
            for u in o.heard-before:
                self.group_time_home[o,u]=now

    def arrive(self,obj):
        if obj.topic in lc.sb.PRIVATE and self.home[obj.sender] in self.expiry:
            self.exposed[obj]=self.home[obj.sender] not in self.warm
        return super().arrive(obj)


CATEGORIES=('out','cold','in','local','follow','weak')
MEASURES=('n','ten','thirty','minute','confirmed','proof180','delivered')
EXTRA='warm silent rescue_us label_bytes leaf_status_count leaf_status_us leaf_short_us network_status_count network_status_us network_short_us'.split()
SERVICES=('home_samples','home_landed','home_alerts','home_alert_ok','weak_alerts','weak_alert_ok',
          'home_listeners','home_heard','home_group60','home_group180')


def measure(m,name,seed):
    r=baseline(m,name,seed)
    c=m.cost.copy()
    c.update(m.router.c)
    assert c['network_status_us']==r['status_us']
    assert sum(m.control_beats.values())+c['silent']==len(LEAVES)*(m.stop-m.first)
    assert not c['rescue_us']%MAP and c['rescue_us']<=r['ext_mgmt']
    assert not c['silent'] or m.schedule.grant>1
    for g in m.groups:
        if not START<=g[0].born<END:
            continue
        stop=g[0].born+H
        i,j=(m.home[o.sender] for o in g[:2])
        if i not in LEAVES and j not in LEAVES:
            continue
        for idx,o in enumerate(g):
            dest=next(iter(o.targets.values()))[0]
            tags=[]
            if i==j:
                tags.append('local')
            if idx:
                tags.append('follow')
            elif i in LEAVES:
                tags.append('out')
                if m.exposed.get(o):
                    tags.append('cold')
            else:
                tags.append('in')
            if 'weak' in (m.radio.tier[o.sender],m.radio.tier[dest]):
                tags.append('weak')
            submitted=o in m.generated and o.born<stop
            got=m.done.get(o.serial,stop) if submitted else stop
            ack=m.receipts.get(o)
            verified=m.done.get(ack.serial,stop) if ack else stop
            for tag in tags:
                c[tag+'_n']+=1
                c[tag+'_confirmed']+=verified<stop
                c[tag+'_delivered']+=got<stop
                for deadline,label in ((10,'ten'),(30,'thirty'),(60,'minute')):
                    c[tag+'_'+label]+=got<stop and got-o.born<=deadline*S
                c[tag+'_proof180']+=verified<stop and verified-o.born<=180*S
    assert c['local_n']==r['local_branch_planned'] and c['local_ten']==r['local_branch_10']
    assert c['out_n']+c['in_n']+c['follow_n']==r['home_leaf_planned']
    for u,at in m.issued:
        if START<=at<END and m.home[u] in LEAVES:
            c['home_samples']+=1
            c['home_landed']+=(u,at) in m.landed
    for o in m.alarms:
        if not START<=o.born<END or m.home[o.sender] not in LEAVES:
            continue
        ok=m.alarm_done.get(o,o.expires)<o.expires
        c['home_alerts']+=1
        c['home_alert_ok']+=ok
        if m.radio.tier[o.sender]=='weak':
            c['weak_alerts']+=1
            c['weak_alert_ok']+=ok
    for o,users in m.resident_groups.items():
        if START<=o.born<END:
            for u in users:
                if m.home[u] in LEAVES:
                    c['home_listeners']+=1
                    c['home_heard']+=u in o.heard
                    c['home_group60']+=m.group_time_home.get((o,u),END+H)-o.born<=60*S
                    c['home_group180']+=m.group_time_home.get((o,u),END+H)-o.born<=180*S
    keys=EXTRA+list(SERVICES)+[tag+'_'+k for tag in CATEGORIES for k in MEASURES]
    base_fields='seed resident_trace resident_planned resident_verified resident_10 resident_60 home_leaf_planned home_leaf_verified home_leaf_10 home_leaf_60 home_leaf_complete heard listeners samples landed alarms alarms_done ext_grant ext_page ext_mgmt ext_relay ext_down leaf_us tower_us backhaul_us'.split()
    return dict(home=name,plan=m.study_name,**{k:r[k] for k in base_fields},
                **{k:c[k] for k in keys},license=op.LICENSE)


def simulate(job):
    name,plan,seed=job
    with (patch.object(op,'Operator',Home),patch.object(op,'Router',LinkLedger),
          patch.object(op,'measure',measure),patch.object(Home,'schedule',PLANS[plan]),
          patch.object(Home,'study_name',plan,create=True)):
        return op.simulate((name,seed))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--workers',type=int,default=1)
    cli.add_argument('--plans',nargs='+',choices=PLANS,default=list(PLANS))
    cli.add_argument('--seeds',nargs='+',type=int,default=SEEDS)
    cli.add_argument('--homes',nargs='+',choices=CASES,default=CASES)
    args=cli.parse_args()
    if not __debug__ or args.workers<1 or len(args.seeds)!=len(set(args.seeds)):
        cli.error('Enable assertions and use distinct seeds with positive workers')
    jobs=[(name,plan,seed) for plan in args.plans for name in args.homes for seed in args.seeds]
    with Pool(args.workers,maxtasksperchild=5) as pool:
        writer=None
        for row in pool.imap(simulate,jobs):
            if writer is None:
                writer=csv.DictWriter(sys.stdout,list(row),lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)
            sys.stdout.flush()


if __name__=='__main__':
    main()
