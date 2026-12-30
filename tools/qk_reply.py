#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Offline experiments on v1. Prior downlink addressees can get a short reply opportunity."""
import argparse
from collections import Counter,defaultdict
from dataclasses import dataclass,replace
import json
from pathlib import Path
import random
from unittest.mock import patch

import qk_causal as base
import qk_simplify as packed
import qk_policy
from qk_causal import b,conv,sb,HOUR,START,END

@dataclass(frozen=True)
class Plan:
    borrow: bool = False
    reserve: int = 0
    age: int = 1
    compact: bool = False
    fast_ack: bool = False
    echo: bool = False

PLANS = dict(v1=Plan(),tilt=Plan(),reply=Plan(reserve=3),one=Plan(reserve=1),
             hold=Plan(reserve=3,age=3),borrow=Plan(True),both=Plan(True,3),
             short=Plan(True,compact=True),joint=Plan(True,3,compact=True))
PLANS.update(feedback=Plan(True,compact=True,fast_ack=True),
             repeat=Plan(True,compact=True,fast_ack=True,echo=True),
             answer=Plan(True,3,compact=True,fast_ack=True))
PLANS.update(double=Plan(True,compact=True,echo=True))
for label in ('prompt','paced','ideal','fair','nudge','guarded','spare','rescue','protect','spread','entry','entry30','metered'):
    PLANS[label]=replace(PLANS['repeat'],reserve=1 if label=='nudge' else 0)
ACK=b.q.rf(7,100)
ACK_TURN=ACK+90000
SEEDS = sb.s.SEEDS + tuple(range(30610,30618))

@dataclass(frozen=True)
class Window(conv.Layout):
    short: bool = False
    @property
    def lengths(self):
        if not self.short:
            return super().lengths
        return tuple(b.q.rf(sf,72)+30000 for sf in [8]*self.edge+[7]*self.fast)


def shape(phase,plan,old):
    events,f=old
    credit=sum(w*n for k,r,a,n,w in events if r=='SR' and k in ('S','P')) if phase in b.ROWS else 0
    # Only a pre-negotiated, sensor-free SR can move the whole row.
    if not plan.borrow or not credit:
        credit=0
    windows=[]
    for j in range(3):
        extra = (2,1,1)[j] if credit else 0
        if plan.compact:
            extra=(3 if credit<450000 and j==2 else 4) if credit else 1
        if plan.fast_ack:
            extra = (2,3,3 if credit>=450000 else 2)[j] if credit else int(j==0)
        win=Window(**dict(vars(sb.s.LAYOUT),fast=3+extra,pipeline=not plan.compact),short=plan.compact)
        windows.append(win)
    out,parcels,waves=[],{},[]
    t=f['start_us']
    for k,r,at,n,w in events:
        if credit and k in ('S','P') and r=='SR':
            continue
        if credit and k=='R' and r=='<SR' and len(waves)==1:
            t+=28000
        if k=='W':
            w=sum(windows[len(waves)].lengths)
            if plan.fast_ack and len(waves)<2:
                w+=ACK_TURN
            waves.append(t)
        if k=='R':
            parcels[t]=f['parcel_bytes'][at]
        out.append((k,r,t,n,w))
        t+=n*w
    assert t<=f['close_us'] and t<=9700000
    turns=[(r,at,at+w) for k,r,at,n,w in out if k=='R']
    for j in (0,4):
        for k,delay in enumerate((28000,100000,28000)):
            assert turns[j+k+1][1]-turns[j+k][2]>=delay
    for role in ('SR','LR'):
        uses=[(a-28000,z) if r.endswith('>') else (a,z+28000)
              for r,a,z in turns if r.strip('<>')==role]
        assert min(y[0]-x[1] for x,y in zip(uses,uses[1:]))>=0
    return out,dict(f,close_us=t,parcel_bytes=parcels,sr_wave_us=waves,
                    reply_windows=windows,credit=credit)


def grant(role,history,winners,packed_ids):
    if role!='SR':
        return qk_policy.grant_size(role,history,winners,packed_ids)
    # Two more bytes for the expanded bitmap and vacancy map. Four lease
    # identifiers are repurposed on beats without active demand leases.
    assert 0<=winners<=32 and max(history)<=12 and packed_ids
    # At exceptional load keep a single selector beat before exceeding
    # the compact grant budget. The scheduler omits the old repair hints.
    for kept in (4,3,2,1):
        size=105+qk_policy.selector_bytes(role,winners+sum(list(history)[-kept:]),True)
        if size<=152:
            return size,kept
    raise ValueError('grant overflow')


class Reply(base.Causal):
    def setup_case(self,work,variant,rate,burst):
        self.rule=PLANS[variant]
        self.tag=variant
        self.log=Counter()
        self.dests=defaultdict(list)
        self.dice=random.Random(self.a.seed+345892)
        self.setup_dialogues(work,'v1' if variant=='v1' else 'tilt',burst,rate)
        if self.rule.borrow and (self.private_only or self.rule.compact):
            rule=self.rule if self.private_only else replace(self.rule,borrow=False)
            self.shapes=[shape(j,rule,old) for j,old in enumerate(self.shapes)]
        return self

    def receive_down(self,d,pri,t,*args):
        # Based on transmission, never the receiver's success or next reply.
        if self.rule.reserve and d.post.topic in sb.PRIVATE and not d.copies:
            self.dests[d.site].append((self.tick,sb.target(d)))
        super().receive_down(d,pri,t,*args)

    def prepare(self,beat):
        super().prepare(beat)
        self.hints={}
        self.special={}
        for i in self.sites['SR']:
            mapping={}
            if self.rule.reserve and not self.allocated[i]:
                self.dests[i]=[(k,u) for k,u in self.dests[i] if k>=self.tick-self.rule.age]
                for _,u in reversed(self.dests[i]):
                    if u in self.primary or u in self.fallback or u in mapping:
                        continue
                    # Fixed protected position zero. Its owner is named by
                    # the signed grant, once per window, expiring this beat.
                    mapping[u]=(len(mapping)+self.tick)%3
                    if len(mapping)==self.rule.reserve:
                        break
                self.log['invited']+=len(mapping)
            self.hints[i]=mapping
            if self.rule.borrow and beat in b.ROWS:
                if self.private_only:
                    self.log['credit_us']+=self.frame['credit']
                    self.primary.difference_update(self.primaries[i])
                    self.primary.discard(self.zero[i])
                else:
                    # Keep occupied and catch-up positions unchanged. The
                    # following row consists of seven fixed 49.344 ms slots.
                    free=[k for k,u in enumerate(self.primaries[i]) if u not in self.enrolled]
                    self.special[i]=free
                    self.log['credit_us']+=49344*len(free)

    def catchup(self,i,now,width):
        super().catchup(i,now,width)
        free=self.special.get(i)
        if not free:
            return
        # An SF5 contention pool only for high-margin senders. The snapshot
        # at row start does not include later arrivals or the result of a TX.
        choices=defaultdict(list)
        for u in sorted(self.pending[i]):
            if (u in self.tried or u in self.primary or u in self.fallback or u in self.allocated[i]
                or self.fail[u] or self.retry[u]>self.tick or self.radio.estimate[u]<14
                or not self.clean(u) or not self.source[u] or self.source[u][0].born>now+width
                or not self.hears(u) or self.dice.random()>.45):
                continue
            self.tried.add(u)
            choices[self.dice.choice(free)].append(u)
        for j,users in choices.items():
            self.loans[i].append(j)
            self.borrowed[i][j]=[(u,False) for u in users]
            self.log['extra_tx']+=len(users)

    def wave(self,i,now,n,width,occupied):
        if not self.rule.borrow or not (self.private_only or self.rule.compact):
            return super().wave(i,now,n,width,occupied)
        index=self.frame['sr_wave_us'].index(now%b.BEAT)
        save=self.layout
        self.layout=self.frame['reply_windows'][index]
        ack=self.rule.fast_ack and index<2
        width-=ACK_TURN if ack else 0
        assert sum(self.layout.lengths)==width
        self.attempted={}
        self.taken=set()
        try:
            conv.Conversation.wave(self,i,now,n,width,occupied)
        finally:
            self.layout=save
        if ack and self.attempted:
            # One signed, self-contained, bounded list of decoded slot IDs.
            # No new TX authority. Silence / missed mini-map => wait for v1.
            self.tx(i,ACK,'mgmt')
            self.log['maps']+=1
            self.meter['rx']+=ACK*len(self.attempted)
            for u,ok in self.attempted.items():
                heard=(self.dice.random()>=self.a.control_loss and self.radio.pass_rf(u,7,False))
                if self.tag=='metered':
                    # The failed sender knows the age of its own head post.
                    # Limit early negative-ACK retries to live deadlines.
                    fifo=self.source[u]
                    if not fifo or fifo[0].born+b.BEAT<self.tick*b.BEAT+self.frame['sr_wave_us'][index+1]+950000:
                        continue
                if self.tag=='paced' and len(self.used_centers[u])>=2:
                    continue
                if not ok and heard:
                    self.tried.discard(u)
                    self.retry[u]=self.tick
                    self.defer[u]=index+1
                    self.log['retry_open']+=1

    def upload(self,u,*args,**kw):
        before=self.stats['client_us']
        super().upload(u,*args,**kw)
        if self.rule.fast_ack and 'express_sf' in kw and not kw.get('primary') and self.home[u] in self.sites['SR'] and self.stats['client_us']!=before:
            self.attempted[u]=self.decoded
            if len(self.used_centers[u])>1:
                self.log['retry_tx']+=1

    def extra_copy(self,d):
        if (self.tag=='metered' and d.post.topic in sb.PRIVATE and
                self.cells[d.site]['role']=='SR' and (self.radio.estimate[sb.target(d)]<6
                or d.last-d.post.born>b.BEAT or bool(self.scheduled[d.site]))):
            # Avoid adding a second copy behind a waiting job. Keep v1
            # fallback for marginal clients and for cold pages.
            return super().extra_copy(d)
        if self.tag in ('protect','spread') and d.post.topic in sb.PRIVATE and self.cells[d.site]['role']=='SR':
            if self.radio.estimate[sb.target(d)]<(6 if self.tag=='protect' else 9):
                return super().extra_copy(d)
        if self.tag in ('guarded','spare','rescue') and d.post.topic in sb.PRIVATE and self.cells[d.site]['role']=='SR':
            margin=self.radio.estimate[sb.target(d)]
            # Keep the original cold paging rule. Only proactively repeat
            # newly transmitted posts. A gap repair is not a fresh post.
            if d.copies==2 and not d.cold and margin<(12 if self.tag=='guarded' else 8):
                self.enqueue_dl(d,(self.tick+12)*b.BEAT,1)
                return True
            if self.tag=='spare' and d.copies==1 and not d.cold and margin>=12:
                return False
            if self.tag=='rescue' and d.copies==1 and not d.cold and margin>=9 and self.hist[d.site][-1]>=9:
                return False
        if (self.rule.echo and self.cells[d.site]['role']=='SR' and d.post.topic in sb.PRIVATE
                and d.copies==1 and not d.cold):
            self.enqueue_dl(d,d.last+1,1)
            return True
        return super().extra_copy(d)

    def open_position(self,plan,u,assigned,index,slots):
        if index==1 and (self.tag=='entry' or (self.tag=='entry30' and self.tick%3==0)):
            # Withhold the last open SF7 position for an access request.
            # Prior leases never use this position.
            slots=[j for j in slots if j!=plan.slots-1]
        owners=self.hints[self.home[u]]
        if self.rule.fast_ack and self.used_centers[u]:
            slots=[j for j in slots if conv.uplink_center(self.home[u],self.tick,index,j)
                   not in self.used_centers[u]]
        if owners.get(u)==index and 0 in slots:
            self.log['claimed']+=1
            self.window_tx[index]+=1
            return 0
        if u in owners and owners[u]>index:
            p=self.source[u]
            if p and p[0].born+b.BEAT>=self.tick*b.BEAT+self.frame['sr_wave_us'][owners[u]]+950000:
                return None
        if index in owners.values():
            assert not assigned
            slots=[j for j in slots if j!=0]
        if not slots or not any(j<plan.edge for j in slots) or not any(j>=plan.edge for j in slots):
            return None
        if self.tag in ('prompt','paced','ideal','fair','nudge','guarded','spare','rescue','protect','spread','entry','entry30','metered'):
            # Fresh posts take the first window. Some variants keep a strong
            # client on the fast class after two consecutive failed sends.
            if not index and self.fail[u] and u not in self.defer and self.tag!='ideal':
                self.defer[u]=self.rnd.randrange(2)
            if index<self.defer.get(u,0):
                return None
            weak=self.radio.estimate[u]<6 or (self.tag in ('prompt','guarded','spare','rescue','protect','spread','entry','entry30','metered') and self.fail[u]>=2)
            pool=[j for j in slots if j<plan.edge] if weak else slots
            if self.tag=='ideal':
                # Diagnostic centralized allocator with impossible knowledge of
                # all ready senders. No RF or clock improvement.
                pool=[j for j in pool if j not in self.taken]
                if not pool:
                    return None
                pos=min(pool) if weak else max(pool)
                self.taken.add(pos)
            else:
                if not weak and self.rnd.random()<.67:
                    pool=[j for j in slots if j>=plan.edge]
                pos=self.rnd.choice(pool)
            self.window_tx[index]+=1
        else:
            pos=super().open_position(plan,u,assigned,index,slots)
        if pos is not None and pos>=6:
            self.log['extra_tx']+=1
        return pos


def trial(work,variant,seed,rate=1800,burst=6):
    m=conv.scenario('dense','double',seed,simulation=Reply)
    m.setup_case(work,variant,rate,burst)
    manager=grant if m.rule.borrow else qk_policy.grant_size
    with patch.object(packed,'grant_size',manager):
        m.run().summary()
    audit=base.audit(m)
    results=m.result()
    assert m.stats['samples']==80*len(m.enrolled)
    c=base.score(m)
    local=c['SR local']
    assert len(m.done)==len(m.lat['local'])+len(m.lat['routed'])
    stats=m.stats
    keys=('samples','sensor_core','weak_fresh','on_time','regional_wanted','relay_chat_drop','relay_reading_drop')
    count=Counter({k:stats[k] for k in keys})
    count.update(m.radio.sensors)
    count.update(m.log)
    count.update(audit['SR'])
    count.update(regional=len(m.lat['regional']),rx_us=m.meter['rx'],client_us=stats['client_us'],
                 clients=len(m.clients),site_hours=4*len(m.sites['SR']))
    for group in m.groups:
        p=group[0]
        if not START<=p.born<END or p.topic!='local' or m.cells[m.home[p.sender]]['role']!='SR':
            continue
        for msg in group:
            dest=next(iter(msg.targets.values()))[0]
            if m.radio.tier[dest]!='weak':
                continue
            count['weak_planned']+=1
            t=m.done.get(msg.serial) if msg in m.generated else None
            if t and t<p.born+HOUR:
                count['weak_done']+=1
                count['weak10']+=t-msg.born<=b.BEAT
    return dict(work=work,variant=variant,seed=seed,rate=rate,burst=burst,local=local,cross=c.get('intersite',{}),
                count=count,sr=results['SR']['counts'],peak=m.role_peak['SR']/b.SECOND)


def panel():
    for label in PLANS:
        yield 'awake',label,1800,6,SEEDS[:4 if label in ('one','hold') else 8]
    for label in ('tilt','protect','metered'):
        yield 'awake',label,1800,6,SEEDS[8:]
    for label in ('tilt','reply','borrow','both','short','joint','feedback','repeat','answer',
                  'double','paced','ideal','fair','nudge','prompt','guarded','spare','rescue','protect','spread','metered'):
        n=8 if label in ('tilt','prompt','guarded','spare','rescue','protect','spread','metered') else 4
        yield 'standby',label,1800,6,SEEDS[:n]
    for label in ('tilt','reply','borrow','both','short','fair','prompt','guarded','spare','rescue','protect','spread','metered'):
        n=4 if label in ('fair','guarded','rescue') else 8
        yield 'busy',label,1800,6,SEEDS[:n]
    for label in ('tilt','prompt','protect','spread','metered'):
        for rate,burst in ((1500,6),(2100,6),(1800,12)):
            yield 'awake',label,rate,burst,SEEDS[:4]


def aggregate(rows):
    f=rows[0]
    result=dict(work=f['work'],variant=f['variant'],rate=f['rate'],burst=f['burst'],
                seeds=' '.join(str(r['seed']) for r in rows))
    local,c,sr,cross=[sum((Counter(r[k]) for r in rows),Counter()) for k in ('local','count','sr','cross')]
    pct=b.pct
    for key in ('dialogues','planned','sent','in10','in60','delivered','all60','complete','reply10'):
        result[key]=local[key]
    for key in ('in10','in60','delivered','first10','all10','all60','complete'):
        result[key+'_pct']=pct(local[key],local['dialogues' if key in ('all10','all60','complete','first10') else 'planned'])
    result['reply10_pct']=pct(local['reply10'],5*local['dialogues'])
    result['cross_complete_pct']=pct(cross['complete'],cross['dialogues'])
    for key in ('weak_planned','weak10','weak_done','invited','claimed','maps','retry_tx','extra_tx',
                'samples','sensor_core','on_time','weak_samples','weak_fresh','regional_wanted','regional',
                'relay_chat_drop','relay_reading_drop','shared','collisions'):
        result[key]=c[key]
    for num,den in [('weak10','weak_planned'),('weak_done','weak_planned'),('claimed','invited'),
                    ('sensor_core','samples'),('on_time','samples'),('weak_fresh','weak_samples'),
                    ('regional','regional_wanted'),('collisions','shared')]:
        result[num+'_pct']=pct(c[num],c[den])
    result.update(served_h=round(2*sr['served']/c['site_hours'],2),
                  overflow=sr['overflow'],peak_tx_s=max(r['peak'] for r in rows),
                  sr_tx_s_h=round(2*sr['air_us']/c['site_hours']/b.SECOND,3),
                  sr_credit_s_h=round(c['credit_us']/c['site_hours']/b.SECOND,3),
                  map_tx_s_h=round(c['maps']*ACK/c['site_hours']/b.SECOND,3),
                  license=sb.idle.LICENSE)
    return result


def load(job):
    work,variant,seed,rate,burst,read,save=job
    name=f'{work}-{variant}-{seed}-{rate}-{burst}.json'
    if read:
        r=json.loads((read/name).read_text())
        if tuple(r[k] for k in ('work','variant','seed','rate','burst'))!=job[:5]:
            raise ValueError('wrong input '+name)
        return r
    r=trial(*job[:5])
    if save:
        with (save/name).open('x') as f:
            json.dump(r,f)
    return r


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--study',action='store_true')
    p.add_argument('--work',choices=('awake','standby','busy'),nargs='+',default=['awake'])
    p.add_argument('--plans',choices=PLANS,nargs='+',default=['tilt','reply','borrow','both','protect'])
    p.add_argument('--rates',type=int,nargs='+',choices=base.RATES,default=[1800])
    p.add_argument('--burst',type=int,choices=range(19),default=6)
    p.add_argument('--seeds',type=int,nargs='+',default=SEEDS[:8])
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--per-seed',action='store_true')
    paths=p.add_mutually_exclusive_group()
    paths.add_argument('--read',type=Path)
    paths.add_argument('--save',type=Path)
    a=p.parse_args()
    if a.save:
        a.save.mkdir(parents=True,exist_ok=True)
    cases=list(panel()) if a.study else [(w,v,r,a.burst,a.seeds) for w in a.work for r in a.rates for v in a.plans]
    jobs=[(w,v,s,r,k,a.read,a.save) for w,v,r,k,seeds in cases for s in seeds]
    if len(set(jobs))!=len(jobs):
        p.error('duplicate jobs')
    if a.workers==1:
        results=list(map(load,jobs))
    else:
        from multiprocessing import Pool
        with Pool(a.workers) as pool:
            results=pool.map(load,jobs,chunksize=1)
    if a.per_seed:
        sb.idle.write(aggregate([r]) for r in results)
    else:
        it=iter(results)
        sb.idle.write(aggregate([next(it) for _ in seeds]) for *_,seeds in cases)


if __name__=='__main__':
    main()
