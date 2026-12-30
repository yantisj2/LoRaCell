#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original datasets CC BY 4.0.
"""Matched, dynamic 24-site recovery experiments. Offline only."""
from argparse import ArgumentParser
from collections import Counter, defaultdict, OrderedDict
from dataclasses import dataclass, replace
import json
from multiprocessing import Pool
from pathlib import Path
import sys
from unittest.mock import patch

import loracell_delivery as dl
from loracell_delivery import START, END, H, S, d, shared, lc, t, GRAPHS
from loracell_priority import Queue
from loracell_spare import gate

MATCHED=(61305,61319,61330,61342,61343,61353,61356,61359)
LEVELS=('eighth','plus')
CLOCKS=(10,20,30,60,120,180,600,3600)
ADDITIONAL=[key+str(s) for key in dl.SPLITS for s in CLOCKS if s not in dl.LIMITS]
STAGES=[a+b for a in ('dm_','ack_') for b in ('source','transit','receiver')]
OTHER=['blocked','local_30','remote_30','local_60','remote_60','fresh_frames','four_items',
       'optional_dm','optional_ack','group_gaps','gap_10','gap_20','gap_30','gap_60',
       'reopened','overflow','probes','cached_receipts']
FIELDS=d.FIELDS+dl.EXTRA+ADDITIONAL+STAGES+OTHER


@dataclass(frozen=True)
class Policy:
    compact:bool=False
    recovery:bool=False
    reopen:tuple=()
    probe:tuple=()
    records:int=192
    piggy:bool=False
    replay:bool=False


RECOVERY=Policy(compact=True,recovery=True,reopen=(12,36,90,180),probe=(18,45,90))
POLICIES={
    'original':Policy(),
    'pack':Policy(compact=True),
    'room':RECOVERY,
    'mask':replace(RECOVERY,piggy=True),
    'resend':replace(RECOVERY,piggy=True,replay=True),
}


base_next=Queue.next_packet


def pack(self,now,cut,c):
    # A locally routed datagram still uses IP on every site LAN. Suppress
    # the fixed outer IPv4/UDP pair ONLY over the point-to-point LoRa hop.
    # Preserve the 24 B link envelope, every object, and selective custody.
    seq=self.custody.seq
    batch=base_next(self,now,cut,c)
    if batch is None or self.custody.seq==seq:
        return batch
    batch.size-=28
    choices=[]
    for k,q in enumerate(self.queue):
        if (q and q[0][0]<=cut and q[0][2]>now and batch.size+t.tr.COST[k]<=216):
            choices.append((k==t.tr.SENSOR,q[0][0],k))
    if choices:
        k=min(choices)[2]
        batch.items.append(self.queue[k].popleft())
        batch.size+=t.tr.COST[k]
        self.n-=1
    assert batch.size==24+sum(t.tr.COST[item[1]] for item in batch.items)<=216
    c['fresh_frames']+=1
    c['four_items']+=len(batch.items)>=4
    return batch


class RecoveryOps:
    recovery_config=Policy()

    def install(self):
        super().install()
        self.normal_limits=self.limits[:]
        self.opportunity=Counter()
        self.outstanding=[{} for _ in self.cells]
        self.timers=defaultdict(list)
        self.proof_cache=[OrderedDict() for _ in self.cells]
        self.pending_check=defaultdict(list)
        self.local_pending=defaultdict(set)
        self.accepted_data=defaultdict(set)

    def arrive(self,p):
        super().arrive(p)
        schedule=self.recovery_config.probe
        if (schedule and p.topic in lc.sb.PRIVATE and not self.urgent(p)
                and p not in self.originals and not hasattr(p,'inquiry')):
            if len(self.local_pending[p.sender])<32:
                self.local_pending[p.sender].add(p)
                self.pending_check[p.born//t.B+schedule[0]].append((p,0))

    def enqueue_dl(self,job,due,priority):
        p=job.post
        if self.recovery_config.probe and p in self.originals and not priority and not job.copies:
            table=self.proof_cache[job.site]
            table[self.originals[p]]=p
            if len(table)>512:
                table.popitem(last=False)
        return super().enqueue_dl(job,due,priority)

    def prepare(self,beat):
        # The original limits also index protected return appointments.
        # Do not change those indexes when opening extra downlink capacity.
        self.limits=self.normal_limits
        if self.recovery_config.recovery:
            self.return_snapshot={i:self.reserved[i].copy() for i in t.HUBS}
        for i,p,index in self.timers.pop(self.tick,()):
            if p not in self.outstanding[i]:
                continue
            when=self.tick*t.B
            offsets=self.recovery_config.reopen
            if when<p.expires:
                job=t.b.Delivery(p,i,channel=self.outstanding[i][p])
                job.reopened=True
                self.enqueue_dl(job,when,1)
                self.opportunity['reopened']+=1
            if index+1<len(offsets) and when<p.expires:
                self.timers[self.tick+offsets[index+1]-offsets[index]].append((i,p,index+1))
            else:
                del self.outstanding[i][p]
        super().prepare(beat)
        schedule=self.recovery_config.probe
        for p,idx in self.pending_check.pop(self.tick,()):
            u=p.sender
            if p not in self.local_pending[u]:continue
            now=self.tick*t.B
            # A locally unconfirmed client uses one real, full-sized UL to
            # ask for its receipt. No second application submission.
            if now<p.expires and p not in self.source[u] and len(self.source[u])<12:
                inquiry=t.b.Post(now,u,p.topic,p.targets,0,min(p.expires,now+6*t.B))
                inquiry.inquiry=p
                self.arrive(inquiry)
                self.opportunity['probes']+=1
            if idx+1==len(schedule) or now>=p.expires:
                self.local_pending[u].discard(p)
            else:
                self.pending_check[p.born//t.B+schedule[idx+1]].append((p,idx+1))

    def first_upload(self,p):
        # The model's serial represents an ordered sender ID in this admission.
        # Retain only the newest 32 IDs. Reject a replay below this window.
        window=self.accepted_data[p.sender]
        if p.serial in window or (len(window)==32 and p.serial<min(window)):
            return False
        if len(window)==32:
            window.remove(min(window))
        window.add(p.serial)
        return True

    def route(self,p,site,targets,now):
        if hasattr(p,'inquiry'):
            assert p.sender==p.inquiry.sender and site==self.home[p.sender]
            ack=self.proof_cache[site].get(p.inquiry)
            if ack and ack.at_cell<=now<ack.expires:
                self.opportunity['cached_receipts']+=1
                job=t.b.Delivery(ack,site)
                job.reopened=True
                self.enqueue_dl(job,now,1)
            elif (self.recovery_config.replay and now<p.inquiry.expires
                  and self.first_upload(p.inquiry)):
                # The full-sized inquiry carries the original sealed DM.
                # Forward once only when the home tower never accepted it.
                super().route(p.inquiry,site,targets,now)
            return
        if (self.recovery_config.replay and p.topic in lc.sb.PRIVATE and
                p not in self.originals and not self.urgent(p) and not self.first_upload(p)):
            return
        if p in self.originals:
            self.outstanding[site].pop(self.originals[p],None)
        super().route(p,site,targets,now)

    def pages(self):
        if self.recovery_config.recovery:
            # Only optional service changes. Dispatch still requires actual
            # vacant positions, with control, alarms and normal data first.
            self.limits=self.normal_limits[:]
            for i in (*t.HUBS,*self.hot):
                cap=6 if i in t.HUBS else 26
                self.limits[i]=cap
                self.enabled[i]=gate(self.usage_window[i],cap,self.enabled[i],True)
        super().pages()

    def keep(self,d,at,center,offsets):
        # A restarted delivery does not open another sequence of spare copies.
        if getattr(d,'reopened',False):
            return
        super().keep(d,at,center,offsets)

    def receive_down(self,delivery,pri,now,*args):
        p=delivery.post
        offsets=self.recovery_config.reopen
        if (offsets and p.topic in lc.sb.PRIVATE and p not in self.originals and
                not self.urgent(p) and not getattr(delivery,'optional',False) and
                not getattr(delivery,'reopened',False) and not delivery.copies):
            site=delivery.site
            if len(self.outstanding[site])<self.recovery_config.records:
                self.outstanding[site][p]=args[0]
                self.timers[self.tick+offsets[0]].append((site,p,0))
            else:
                self.opportunity['overflow']+=1
        if p.topic=='regional' and START<=p.born<END and delivery.copies==1:
            dt=now-delivery.last
            self.opportunity['group_gaps']+=1
            for s in (10,20,30,60):
                self.opportunity['gap_'+str(s)]+=dt<=s*S
        super().receive_down(delivery,pri,now,*args)
        if self.recovery_config.probe and p in self.originals and p.heard:
            origin=self.originals[p]
            self.local_pending[origin.sender].discard(origin)

    def trunk(self,role,start,width):
        if self.recovery_config.recovery and role[:2]==('return','MR'):
            # A return opportunity is unavailable if a downlink could have
            # triggered a receipt, even if that particular client missed it.
            for site in t.HUBS:
                if (self.tick%6==0 or self.sizes[site]>=111
                        or role[2] in self.return_snapshot[site] or site in self.vacant['MR',role[2]]
                        or site in self.turns_now.get(('MR',role[2]),{})):
                    continue
                u=sorted(self.talkers[site])[(6*self.tick+role[2])%48]
                if (self.clean(u) and u not in self.sent and u not in self.primary and
                        u not in self.fallback and self.hears(u)):
                    self.upload(u,start,width,express_sf=8)
        return super().trunk(role,start,width)

    def assigned_gaps(self,i,u):
        if not self.recovery_config.piggy:
            return ()
        # Same base and 32-bit mask as the ordinary 8-byte repair request.
        # Only gaps this client learned from an actual grant are eligible.
        entries=self.request[i].get(u)
        if not entries:
            return ()
        jobs=sorted((d for d in entries if not d.requested and u not in d.post.heard),
                    key=lambda d:d.post.serial)
        if not jobs:
            return ()
        self.stats['gap_tx']+=1
        return [d for d in jobs if d.post.serial-jobs[0].post.serial<32]

    def compact_size(self,site,role):
        size=super().compact_size(site,role)
        # Six free/busy bits. Omit on a full schedule or if the grant has
        # no room. The rotating client rank is derived from the beat.
        if self.recovery_config.recovery and role=='MR' and self.tick%6 and size<111:
            return size+1
        return size


class Recovery(RecoveryOps,shared.Packed):
    """Receipt and retry policy on the single-radio and hub calendars."""


base_score=dl.score


def measure(m,peer,heard):
    record=base_score(m,peer,heard)
    c=record['counts']
    x=Counter(m.opportunity)
    for group in m.groups:
        if not START<=group[0].born<END:continue
        close=group[0].born+H
        for p in group:
            if p not in m.generated or p.born>=close:
                x['blocked']+=1
                continue
            got=m.done.get(p.serial,close)<close
            if got:
                scope='local' if m.home[p.sender]==next(iter(p.targets)) else 'remote'
                for s in (30,60):
                    x[scope+'_'+str(s)]+=m.done[p.serial]-p.born<=s*S
            obj=m.receipts[p] if got else p
            if got and m.done.get(obj.serial,close)<close:continue
            stage=('source' if m.ups.get(obj,close)>=close else
                   'transit' if getattr(obj,'at_cell',close)>=close else 'receiver')
            x[('ack_' if got else 'dm_')+stage]+=1
    assert x['blocked']==c['all_planned']-c['submitted']
    assert sum(x[k] for k in STAGES[:3])==c['submitted']-c['all_delivered']
    assert sum(x[k] for k in STAGES[3:])==c['all_delivered']-c['all_verified']
    for s in ('30','60'):
        assert x['local_'+s]+x['remote_'+s]==c['dm'+s]
    x['fresh_frames']=m.router.c['fresh_frames']
    x['four_items']=m.router.c['four_items']
    x['optional_dm']=m.usage['repeat_post']
    x['optional_ack']=m.usage['repeat_ack']
    c.update({k:x[k] for k in STAGES+OTHER})
    record['peak_us']=m.peak
    return record


def job(job):
    name,plan,g,level,seed,folder=job
    if folder:
        path=folder/f'{name}-{plan}-{g}-{level}-{seed}.json'
        if path.exists():
            return json.loads(path.read_text())
    policy=POLICIES[name]
    spec=replace(shared.PLANS[plan],gather=policy.recovery)
    with patch.object(Recovery,'recovery_config',policy),patch.object(shared,'Packed',Recovery), \
         patch.dict(shared.PLANS,{plan:spec}), \
         patch.object(dl,'LIMITS',CLOCKS),patch.object(dl,'EXTRA',dl.EXTRA+ADDITIONAL), \
         patch.object(dl,'score',measure),patch.object(Queue,'next_packet',pack if policy.compact else base_next):
        result=dl.job((plan,g,level,seed,None))
    if folder:
        with path.open('x') as f:json.dump(result,f)
    return result


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--cache',type=Path,help='Use an empty directory after any model changes')
    p.add_argument('--per-seed',type=Path)
    p.add_argument('--plans',nargs='+',choices=('range','range4'),default=['range','range4'])
    p.add_argument('--policies',nargs='+',choices=POLICIES,default=list(POLICIES))
    p.add_argument('--graphs',nargs='+',choices=GRAPHS,default=GRAPHS)
    p.add_argument('--levels',nargs='+',choices=LEVELS,default=['plus'])
    p.add_argument('--seeds',nargs='+',type=int,default=MATCHED)
    a=p.parse_args()
    if not __debug__ or a.workers<1 or len(a.seeds)!=len(set(a.seeds)):
        p.error('Use assertions, positive worker count and distinct seeds')
    if a.cache:a.cache.mkdir(exist_ok=True,parents=True)
    cases=[(n,plan,g,level) for level in a.levels for n in a.policies for plan in a.plans for g in a.graphs]
    jobs=[(*case,seed,a.cache) for case in cases for seed in a.seeds]
    totals=[]; trials=[]; traces={}
    with Pool(a.workers,maxtasksperchild=6) as pool:
        results=pool.imap(job,jobs,chunksize=1)
        for name,plan,g,level in cases:
            rows=[next(results) for _ in a.seeds]
            for s,row in zip(a.seeds,rows):
                sig=(row['trace'],*[row['counts'][k] for k in ('samples','regional_wanted','all_planned','calm','busy','alarm_n','urgent_n')])
                assert traces.setdefault((level,s),sig)==sig
            for s,items in [*zip(a.seeds,[[row] for row in rows]),(None,rows)]:
                c={k:sum(row['counts'][k] for row in items) for k in FIELDS}
                row=dict(policy=name,graph=g,plan=plan,load=level,radios=items[0]['radios'],
                         seeds=str(s) if s else ' '.join(map(str,a.seeds)),hours=2*len(items),**c,
                         passed=sum(100*r['counts']['all_verified']>=99*r['counts']['all_planned'] for r in items),
                         tower_tx_s_h=round(sum(r['tx_us'] for r in items)/len(items)/4e6,3),
                         peak_s=round(max(r['peak_us'] for r in items)/1e6,3),
                         trace=items[0]['trace'] if s else '',license='CC BY 4.0, Jonathan Yantis')
                (trials if s else totals).append(row)
    d.write(sys.stdout,totals)
    if a.per_seed:
        with a.per_seed.open('w',newline='') as f:d.write(f,trials)


if __name__=='__main__':
    main()
