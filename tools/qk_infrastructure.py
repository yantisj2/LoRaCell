#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Generated data CC BY 4.0.
"""Offline QK service loss, cold start and re-admission with the mixed frame."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import random
from unittest.mock import patch

from qk_mobility import (Mobile,Traveler,Transfer,BEAT,PRIVATE,SEEDS,frame,b,sb,conv,
                         target,audit)
from qk_control import Custody

FAIL,RESTORE,END=360,540,720
CASES=('intact','loss','weak','weak_intact','pair','flap','join','radio')
RULES=('rush','closed','gated','quota')
SIGNALS=('signal','signal8','miss','six','sixmiss')


def grant_with_gate(role,history,winners,packed):
    """One signed octet. Keep all winner IDs, trim oldest history first."""
    base,limit=(106,152) if role=='SR' else (100,111)
    for depth in (4,3,2,1):
        count=winners+sum(list(history)[-depth:])
        size=base+frame.qk_policy.selector_bytes(role,count,packed)
        if size<=limit:
            return size,depth
    raise ValueError('no room for current grant')


def allowed(code,rank,current,guest=False,six=False):
    """0..63 defer, 64..95 triples, 96..111 sextets, 128..223 one guest."""
    expected=128+rank if guest else 96+rank//6 if six else 64+rank//3
    return current and 0<=rank<96 and code==expected


def powered(case,t):
    if case in ('intact','weak_intact'):
        return True
    if t>=RESTORE:
        return True
    if case=='join':
        return False
    return t<FAIL or case=='flap' and any(k<=t<k+6 for k in (450,480,510))


class Incident(Mobile):
    def setup_incident(self,case,rule,load):
        # Keep all ambient traffic. Ordinary voluntary handoffs are disabled
        # so the failure is the only source of movement between sites.
        self.experiment('staggered','cut','hybrid',load,0)
        self.incident,self.rule_name=case,rule
        self.stop=self.first+1080
        self.sick=set(self.sites['SR'][:2] if case=='pair' else self.sites['SR'][1:2]
                      if case=='radio' else self.sites['SR'][:1])
        self.anchor=self.bridge.parent[min(self.sick)-1]
        self.locals=set(self.talkers[self.anchor])
        self.victims={u for i in self.sick for u in self.talkers[i]}
        self.start_power={u:(self.radio.power[u],self.radio.estimate[u]) for u in self.victims}
        self.sampling.clear()
        self.mobiles={}
        self.areas={}
        self.rank={}
        self.candidates=[]
        g=random.Random(self.a.seed+881043)
        for i in sorted(self.sick):
            order=g.sample(self.talkers[i],96)
            self.candidates+=order[:72]
            for j,u in enumerate(order):
                self.rank[u]=j
                self.sampling[self.positions[u]//b.PRIMARY['SR']].append(u)
                self.mobiles[u]=Traveler(u,j,i,self.anchor,[],0,0)
        g.shuffle(self.candidates)
        self.alt={u:g.uniform(5,13) for u in self.candidates}
        self.weak_anchor=case in ('weak','weak_intact')
        if self.weak_anchor:
            for u in self.locals:
                self.radio.power[u]-=5
                self.radio.estimate[u]-=5
        self.dark=set()
        self.waiting=set()
        self.attached=set()
        self.pending_offer={}
        self.backoff=Counter()
        self.failures=Counter()
        self.approvals=defaultdict(list)
        self.join_rng=random.Random(self.a.seed+181003)
        self.usable=True
        self.epoch=0
        self.good=0
        self.measure=Counter()
        self.reopen=0
        self.t90=None
        self.current=0
        self.rejoin=set()
        self.signaled=rule in SIGNALS
        self.six=rule in ('six','sixmiss')
        self.wake=Counter()
        self.guest_wake=Counter()
        self.scan_rng=random.Random(self.a.seed+87651)
        return self

    def disconnect(self,u):
        i=self.home[u]
        self.waiting.add(u)
        self.source[u].clear()
        self.held.pop(u,None)
        self.talk[i].pop(u,None)
        self.pending[i].discard(u)
        self.request[i].pop(u,None)
        self.confirmed.pop(u,None)
        self.cached[u]=None
        self.last[u]=-100
        self.fail[u]=0
        self.retry[u]=self.tick
        self.records[u].clear()

    def lose(self):
        self.epoch+=1
        self.good=0
        self.usable=False
        self.dark=self.sick.copy()
        self.pending_offer.clear()
        self.approvals.clear()
        self.wake.clear()
        self.guest_wake.clear()
        for i in self.sick:
            for queue in (self.dl[i],self.scheduled[i],self.robust_dl[i],self.feedback[i]):
                queue.clear()
            self.hist[i].clear()
            self.hist[i].extend([0]*4)
            self.private[i]=0
            self.winners[i]=0
            self.depth[i]=4
            if i in self.bridge.parent:
                j=self.bridge.parent[i]
                for edge in ((i,j),(j,i)):
                    # An accepted packet whose status was lost stays
                    # unconfirmed at teardown. Never credit a phantom ACK.
                    lost=sum(p.received>=0 for p in self.peer[edge].pending.values())
                    self.stats['pending_ack']+=lost
                    self.measure['cut_ack']+=lost
                    self.measure['cut_queue']+=len(self.links[edge])
                    self.measure['cut_data']+=len(self.peer[edge].pending)-lost
                    self.links[edge].clear()
                    self.peer[edge]=Custody()
                    self.repeat_status[edge]=0
        for u in sorted(self.victims-self.attached):
            self.disconnect(u)
            self.failures[u]=0
            self.backoff[u]=self.current+3

    def open_cell(self):
        self.dark.clear()
        self.usable=True
        self.reopen=self.current
        self.measure['opened']+=1
        self.pending_offer.clear()
        self.approvals.clear()
        # A new authenticated generation. End guest authorizations before
        # readmission on SR. Do not depend on contacting a dead controller.
        for u in sorted(self.attached):
            self.disconnect(u)
            x=self.mobiles[u]
            self.switch(x,self.transfer(u,x.origin))
            self.radio.power[u],self.radio.estimate[u]=self.start_power[u]
            self.cached[u]=None
        self.attached.clear()
        self.failures.clear()
        self.backoff.clear()

    def transfer(self,u,site):
        x=self.mobiles[u]
        x.request=Transfer(u,self.home[u],site,self.tick)
        return x.request

    def attach(self,site,u):
        if u not in self.waiting:
            return
        if site==self.anchor:
            assert not self.usable and len(self.attached)<8
            self.reserved[site]+=1
            self.switch(self.mobiles[u],self.transfer(u,site))
            self.attached.add(u)
            self.radio.estimate[u]=self.alt[u]
            self.radio.power[u]=b.q.THRESH[7]+3+self.alt[u]
            self.measure['guest_admit']+=1
        else:
            assert self.usable and self.home[u]==site
            self.measure['sr_admit']+=1
            self.cached[u]=site
        self.boundary.add(u)
        self.waiting.remove(u)
        self.pending_offer.pop(u,None)
        self.records[u].clear()

    def advance_state(self):
        t=self.current=self.tick-self.first
        self.boundary.clear()
        if not powered(self.incident,t):
            if self.usable:
                self.lose()
            self.good=0
        elif not self.usable and self.tick%6==0:
            self.good+=1
            if self.good>=(1 if self.rule_name in ('rush','closed') else 3):
                self.open_cell()
        for site,u in self.approvals.pop(self.tick,()):
            self.attach(site,u)
        for u,end in list(self.pending_offer.items()):
            if end<=self.tick:
                del self.pending_offer[u]
        assert len(self.attached)<=8 and self.waiting.isdisjoint(self.attached)
        assert all(self.home[u]==self.anchor for u in self.attached)
        if FAIL<=t<RESTORE:
            self.measure['guest_beats']+=len(self.attached)
        if self.signaled and not self.usable and self.incident!='join':
            self.neighbor_gate()
        if self.signaled and RESTORE<=t<END:
            self.measure['standby_checks']+=sum((t+self.rank[u])%3==0 for u in self.waiting)
        if RESTORE<=t<END:
            online=len(self.victims)-len(self.waiting)-len(self.attached)
            if self.t90 is None and online*10>=9*len(self.victims):
                self.t90=(t-RESTORE)*10
            if t-RESTORE in (30,60,120,179):
                self.measure['up_'+str(t-RESTORE)]=online
        self.hit=set()

    def prepare(self,beat):
        self.advance_state()
        # Preserve original reading times while a device uses a guest slot.
        # Disconnected devices keep no telemetry backlog.
        if beat in b.ROWS:
            for u in self.sampling[b.ROWS[beat]]:
                self.stats['samples']+=1
                if u in self.waiting:
                    self.measure['lost_samples']+=1
                    continue
                q=self.records[u]
                if len(q)==4:
                    q.popleft()
                    self.stats['sensor_overwritten']+=1
                q.append(self.tick*BEAT)
        self.enrolled.difference_update(self.victims)
        frame.Reply.prepare(self,beat)
        self.enrolled.update(self.victims)
        for i,slots in self.special.items():
            self.special[i]=[k for k in slots if self.primaries[i][k] not in self.enrolled]
        self.rejoin=set()
        if self.usable and self.waiting:
            for i in sorted(self.sick):
                self.start_registration(i)

    def tx(self,site,us,key):
        if site not in self.dark:
            if self.signaled and key=='grant' and self.tick%6:
                role=self.role[site]
                sf=self.frame['grant_sf'][role]
                args=role,self.hist[site],self.winners[site],True
                old,depth=frame.grant(*args)
                new,kept=grant_with_gate(*args)
                self.measure['trim']+=kept<depth
                self.measure['compact']+=1
                self.measure['delta_us']+=b.q.rf(sf,new)-b.q.rf(sf,old)
            super().tx(site,us,key)

    def trunk(self,role,start,width):
        if self.dark and role.strip('<>')=='SR':
            all_sr=self.sites['SR']
            self.sites['SR']=[s for s in all_sr if s not in self.dark]
            try:
                super().trunk(role,start,width)
            finally:
                self.sites['SR']=all_sr
        else:
            super().trunk(role,start,width)

    def hears(self,u):
        return u not in self.waiting and self.home[u] not in self.dark and super().hears(u)

    def receives(self,u):
        return u not in self.waiting and self.home[u] not in self.dark and super().receives(u)

    def arrive(self,p):
        super().arrive(p)
        if p.sender in self.waiting:
            self.source[p.sender].clear()
            self.pending[self.home[p.sender]].discard(p.sender)

    def route(self,p,site,targets,now):
        if p.topic in PRIVATE:
            if target(p) in self.waiting:
                return
        else:
            targets=tuple(i for i in targets if i not in self.dark)
        super().route(p,site,targets,now)

    def enqueue_dl(self,d,due,priority):
        if d.site not in self.dark:
            super().enqueue_dl(d,due,priority)

    def offer(self,i,u):
        # One normal authenticated downlink, available from the next beat.
        end=self.tick+4
        self.pending_offer[u]=end
        p=b.Post(self.tick*BEAT,u,'attach',{i:(u,)},-1,end*BEAT)
        p.epoch=self.epoch
        self.enqueue_dl(b.Delivery(p,i),(self.tick+1)*BEAT,0)

    def receive_down(self,d,pri,t,center,sf,bad,outcomes):
        p=d.post
        if p.topic!='attach':
            return super().receive_down(d,pri,t,center,sf,bad,outcomes)
        self.private[d.site]+=1
        u=p.sender
        if (p.epoch!=self.epoch or u not in self.pending_offer or
                (d.site==self.anchor)==self.usable):
            return
        if not bad and self.join_rng.random()>=.06 and u not in self.forced:
            self.approvals[self.tick+1].append((d.site,u))
        else:
            self.pending_offer.pop(u,None)

    def attempt(self,site,u):
        sr=site!=self.anchor
        g=self.join_rng
        if (u not in self.waiting or u in self.pending_offer or u in self.forced
                or self.current<self.backoff[u] or (not self.signaled and g.random()<.05)):
            return False
        k='sr' if sr else 'mr'
        self.measure[k+'_attempts']+=1
        # A short admission-only slot requires a current authenticated invitation.
        sf=7 if sr else 8
        us=b.q.rf(sf,40)
        self.measure[k+'_request_us']+=us
        if sr:
            assert all(us+30000<=p.lengths[-1] for p in self.frame['reply_windows'])
        else:
            assert us+30000<=next(w for kind,r,_,n,w in self.events if kind=='U' and r=='MR')
        self.failures[u]+=1
        self.backoff[u]=self.current+g.randint(1,2**min(5,self.failures[u]))
        return True

    def fresh(self,u):
        missed=self.rule_name in ('miss','sixmiss') and RESTORE+12<=self.current<RESTORE+18
        return not missed and u not in self.forced and self.scan_rng.random()>=.05

    def neighbor_gate(self):
        # A WAIT applies only to this MR. Keep scanning for the original SR.
        t=self.current
        self.invited=None
        open_offer=(self.rule_name=='signal8' and not self.weak_anchor and
                    len(self.attached)+len(self.pending_offer)<8 and len(self.sick)==1)
        code=128+((t-FAIL)//3)%96 if open_offer else 6
        if t<FAIL+3:
            return
        for u in self.candidates:
            if u not in self.waiting or self.guest_wake[u]>t:
                continue
            self.measure['mr_checks']+=1
            self.guest_wake[u]=t+3
            if not self.fresh(u):
                continue
            if code<64:
                self.guest_wake[u]=t+code
            elif allowed(code,self.rank[u],True,guest=True) and t%3==0:
                self.invited=u
            else:
                self.guest_wake[u]=t+3*((self.rank[u]-(code-128))%96 or 96)

    def home_slot(self,u):
        # Learn the rotating row on a normal standby scan, wake at the
        # appointment, and demand a fresh signed invitation on that beat.
        t=self.current
        if u not in self.wake:
            if (t+self.rank[u])%3:
                return None
        elif t<self.wake[u]:
            return None
        if RESTORE<=t<END:
            self.measure['sr_checks']+=1
        width=6 if self.six else 3
        period=96//width
        row,slot=divmod(self.rank[u],width)
        current=(t-self.reopen)%period
        if not self.fresh(u):
            self.measure['missed']+=1
            self.wake[u]=t+3
            return None
        self.wake[u]=t+((row-current)%period or period)
        code=(96 if self.six else 64)+current
        return slot if allowed(code,self.rank[u],True,six=self.six) else None

    def start_registration(self,i):
        # Three or six existing fast positions, one or two per wave.
        # Normal traffic cannot use these while admissions are pending.
        g=self.join_rng
        claims=defaultdict(list)
        users=sorted(u for u in self.waiting if self.origin[u]==i)
        if not users:
            return
        self.rejoin.add(i)
        for u in users:
            if self.rule_name=='rush':
                slot=g.randrange(3)
            elif self.signaled:
                slot=self.home_slot(u)
                if slot is None:
                    continue
            else:
                row,slot=divmod(self.rank[u],3)
                if row!=(self.current-self.reopen)%32:
                    continue
            if self.attempt(i,u):
                claims[slot].append(u)
        for batch in claims.values():
            if len(batch)!=1:
                self.measure['sr_collisions']+=len(batch)
            elif g.random()>=.10:
                self.offer(i,batch[0])

    def open_position(self,plan,u,assigned,index,slots):
        if self.home[u] in self.rejoin:
            stop=plan.slots-(2 if self.six else 1)
            assert all(j<stop for j in self.allocated[self.home[u]].values())
            slots=[j for j in slots if j<stop]
            if not assigned and (not any(j>=plan.edge for j in slots) or not any(j<plan.edge for j in slots)):
                return None
        return super().open_position(plan,u,assigned,index,slots)

    def access(self,i,n):
        claims=super().access(i,n)
        if (i!=self.anchor or self.usable or self.incident=='join'
                or self.rule_name not in ('rush','quota','signal8')):
            return claims
        # Existing leases always win. An ungated neighbor still receives
        # failed requests when its own admission table is already full.
        free=[j for j in range(n) if not any(lease for _,lease in claims.get(j,()))]
        offers=8-len(self.attached)-len(self.pending_offer)
        if not free:
            return claims
        g=self.join_rng
        extra=defaultdict(list)
        users=self.candidates
        if self.rule_name=='signal8':
            users=[] if self.invited is None else [self.invited]
        if self.rule_name=='quota':
            if offers<=0 or self.current%3 or self.weak_anchor:
                return claims
            # Deterministic rotation through eligible preauthorized seats.
            users=[users[((self.current-FAIL)//3)%len(users)]]
        for u in users:
            if self.attempt(i,u):
                extra[g.choice(free)].append(u)
        for j,batch in extra.items():
            existing=claims.get(j,())
            if len(batch)>1 or existing:
                self.measure['mr_collisions']+=len(batch)
                self.hit.update(u for u,_ in existing)
            elif offers>0 and g.random()>=(.25 if self.weak_anchor else .10):
                self.offer(i,batch[0])
                offers-=1
        return claims

    def upload(self,u,*args,**opts):
        if u in self.hit and not opts.get('primary') and not opts.get('robust'):
            opts['collision']=True
        super().upload(u,*args,**opts)

    def record(self,u,lane,before,collision):
        super().record(u,lane,before,collision)
        if u in self.locals and FAIL<=self.current<RESTORE and self.stats['client_us']>before:
            if lane=='shared':
                self.measure['mr_shared']+=1
                self.measure['mr_shared_hit']+=collision

    def collected(self,reading,site,now):
        u,t=reading
        if site in self.bridge.hubs and self.first+FAIL<=t//BEAT<self.first+RESTORE:
            if u in self.locals:
                self.measure['mr_read']+=1
                self.measure['mr_fresh']+=now-t<18*BEAT
            if u in self.victims:
                self.measure['sr_read']+=1
        super().collected(reading,site,now)


def score(m):
    c=m.measure.copy()
    c['clients']=len(m.victims)
    c['mr_samples']=10*len(m.locals)
    c['sr_samples']=10*len(m.victims)
    c['peak_us']=m.peak
    c['t90']=m.t90
    for k in ('source_overflow','relay_chat_drop','relay_reading_drop','sensor_core','samples'):
        c[k]=m.stats[k]
    for p in m.posts:
        if p.topic in PRIVATE:
            continue
        if FAIL<=p.born//BEAT-m.first<RESTORE:
            for ids in p.targets.values():
                for u in ids:
                    if u==p.sender:
                        continue
                    area='sr' if u in m.victims else 'mr' if u in m.locals else 'other'
                    c[area+'_sub']+=1
                    c[area+'_group']+=u in p.heard
    for group in m.groups:
        first=group[0]
        t=first.born//BEAT-m.first
        if not FAIL<=t<END:
            continue
        pair={first.sender,target(first)}
        area='sr' if pair&m.victims else 'mr' if pair&m.locals else 'other'
        stage='out' if t<RESTORE else 'early' if t<RESTORE+60 else 'late' if t>=END-60 else 'mid'
        k=area+'_'+stage
        c[k+'_plan']+=6
        for p in group:
            when=m.done.get(p.serial) if p in m.generated else None
            if not when or when>=first.born+360*BEAT:
                break
            c[k+'_delivered']+=1
            c[k+'_10']+=when-p.born<=BEAT
            c[k+'_60']+=when-p.born<=6*BEAT
        else:
            c[k+'_complete']+=1
    assert c['samples']==len(m.enrolled)*60
    assert c['mr_read']<=c['mr_samples'] and c['sr_read']<=c['sr_samples']
    assert not m.attached and all(m.home[u]==m.origin[u] for u in m.victims)
    assert len(m.done)==len(m.lat['local'])+len(m.lat['routed'])
    if m.rule_name in ('gated','closed'):
        assert not c['mr_attempts']
    if m.rule_name!='rush':
        assert not c['sr_collisions']
    audit(m)
    return c


def simulate(case,rule,load,seed):
    m=conv.scenario('dense','double',seed,simulation=Incident).setup_incident(case,rule,load)
    with patch.object(frame.packed,'grant_size',grant_with_gate if m.signaled else frame.grant):
        m.run().summary()
    return dict(case=case,rule=rule,load=load,seed=seed,c=score(m))


def panel():
    for case,rules in [('intact',('gated',)),('weak_intact',('gated',)),('loss',RULES),
                       ('weak',('rush','gated')),('pair',('rush','gated','quota')),
                       ('radio',('rush','gated','quota')),('flap',RULES),
                       ('join',('rush','closed','gated'))]:
        for rule in rules:
            yield case,rule,'resident',SEEDS if case in ('intact','loss','weak','weak_intact','pair') else SEEDS[:4]
    for case in ('intact','loss'):
        for rule in (('gated',) if case=='intact' else ('rush','gated','quota')):
            yield case,rule,'busy',SEEDS[:4]
    for case in ('intact','loss','weak','pair','join','radio','flap'):
        for rule in SIGNALS:
            if rule=='sixmiss' and case not in ('loss','join'):
                continue
            if rule=='six' and case in ('intact','weak'):
                continue
            if rule=='signal8' and case not in ('loss','radio'):
                continue
            if rule=='miss' and case not in ('loss','join','flap'):
                continue
            yield case,rule,'resident',SEEDS if case=='loss' else SEEDS[:4]
    yield 'loss','signal','busy',SEEDS[:4]
    yield 'loss','six','busy',SEEDS[:4]


def aggregate(rows):
    first=rows[0]
    out={k:first[k] for k in ('case','rule','load')}
    assert all(all(r[k]==v for k,v in out.items()) for r in rows)
    out['seeds']=' '.join(str(r['seed']) for r in rows)
    n=out['runs']=len(rows)
    c=Counter()
    for row in rows:
        c.update({k:v for k,v in row['c'].items() if v is not None})
    times=sorted(row['c']['t90'] for row in rows if row['c']['t90'] is not None)
    out.update(t90_runs=len(times),t90_mean_s=round(sum(times)/len(times),2) if times else None,
               t90_max_s=max(times,default=None),
               peak_site_s=round(max(r['c']['peak_us'] for r in rows)/b.SECOND,4))
    for k in ('clients','opened','guest_admit','guest_beats','mr_attempts','mr_collisions',
              'mr_shared','mr_shared_hit','sr_attempts','sr_collisions','sr_admit','lost_samples',
              'mr_samples','mr_read','mr_fresh','sr_samples','sr_read','source_overflow','samples',
              'sensor_core','relay_chat_drop','relay_reading_drop','cut_ack','cut_data','cut_queue',
              'trim','compact','missed','standby_checks','mr_checks','sr_checks'):
        out[k]=c[k]
    for k,den in [('mr_read','mr_samples'),('mr_fresh','mr_samples'),('sr_read','sr_samples'),
                  ('mr_shared_hit','mr_shared'),('sr_collisions','sr_attempts'),
                  ('mr_collisions','mr_attempts'),('trim','compact')]:
        out[k+'_pct']=b.pct(c[k],c[den])
    for point in (30,60,120,179):
        out['up_'+str(point)+'_pct']=b.pct(c['up_'+str(point)],c['clients'])
    for k in ('mr','sr'):
        out[k+'_attempts_run']=round(c[k+'_attempts']/n,2)
        out[k+'_request_s_run']=round(c[k+'_request_us']/n/b.SECOND,4)
    out['guest_service_pct']=b.pct(c['guest_beats'],c['clients']*(RESTORE-FAIL))
    if first['rule'] in SIGNALS and first['case'] not in ('intact','weak_intact'):
        # Both options listen on their own SR once every three beats
        # during the twelve-beat silent probation, then schedules diverge.
        out['home_checks_client']=round(4+c['sr_checks']/c['clients'],3)
        out['standby_checks_client']=round(c['standby_checks']/c['clients'],3)
    else:
        out['home_checks_client']=out['standby_checks_client']=None
    out['gate_extra_s_site_h']=round(c['delta_us']/b.SECOND/(n*3*24),5)
    for area in ('mr','sr','other'):
        out[area+'_sub']=c[area+'_sub']
        out[area+'_group']=c[area+'_group']
        out[area+'_group_pct']=b.pct(c[area+'_group'],c[area+'_sub'])
        for phase in ('out','early','mid','late'):
            prefix=area+'_'+phase+'_'
            out[prefix+'plan']=c[prefix+'plan']
            for key in ('10','60','delivered','complete'):
                name=prefix+key
                out[name]=c[name]
                out[name+'_pct']=b.pct(c[name]*(6 if key=='complete' else 1),c[prefix+'plan'])
    out['license']=sb.idle.LICENSE
    return out


def execute(job):
    args,read,save=job
    name='-'.join(map(str,args))+'.json'
    if read:
        r=json.loads((read/name).read_text())
        if tuple(r[k] for k in ('case','rule','load','seed'))!=args:
            raise ValueError('wrong scenario '+name)
        return r
    r=simulate(*args)
    if save:
        with (save/name).open('x') as f:
            json.dump(r,f)
    return r


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--study',action='store_true')
    p.add_argument('--case',choices=CASES,default='loss')
    p.add_argument('--rules',choices=RULES+SIGNALS,nargs='+',default=['rush','gated','signal','signal8'])
    p.add_argument('--load',choices=['resident','busy'],default='resident')
    p.add_argument('--seeds',type=int,nargs='+',default=SEEDS[:4])
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--per-seed',action='store_true')
    paths=p.add_mutually_exclusive_group()
    paths.add_argument('--read',type=Path)
    paths.add_argument('--save',type=Path)
    a=p.parse_args()
    cases=list(panel()) if a.study else [(a.case,rule,a.load,a.seeds) for rule in a.rules]
    jobs=[((c,r,l,s),a.read,a.save) for c,r,l,seeds in cases for s in seeds]
    if len(set(jobs))!=len(jobs) or a.workers<1:
        p.error('use unique inputs and a positive worker count')
    if a.save:
        a.save.mkdir(parents=True,exist_ok=True)
    if a.workers==1:
        rows=list(map(execute,jobs))
    else:
        from multiprocessing import Pool
        with Pool(a.workers) as pool:
            rows=pool.map(execute,jobs,chunksize=1)
    if a.per_seed:
        sb.idle.write(aggregate([r]) for r in rows)
    else:
        it=iter(rows)
        sb.idle.write(aggregate([next(it) for _ in seeds]) for *_,seeds in cases)


if __name__=='__main__':
    main()
