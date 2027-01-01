#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Paired native regional multicast experiments on the website service calendars."""
import argparse
from collections import Counter, defaultdict, deque
import csv
from dataclasses import replace
import hashlib
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_repair_order as ordered
from loracell_recovery import RECOVERY, Queue, pack, t, lc, d, dl, shared, START, END, H, S

B=t.B
POLICIES=('base','early','spare','one','ack2','quick')
PLANS=('range','range4','faster','expanded')
TIMES=(10,20,30,60,180,3600)
LIMIT=12*S   # rolling extra TX per site on the access radio, in microseconds


def roster(m, members, placement):
    """Keep the publication clock and other subscriptions. Pairs remap source sites."""
    full=m.net.members['regional']
    assert sum(map(len,full.values()))==104
    if members==104:
        assert placement=='spread'
        return
    assert members in (24,25) and len(full)==24 and placement in ('spread','pairs')
    # First samples are random within each site. One additional seat at hub zero
    # in the 25-person variant gives exactly 24 listeners including remote sites.
    group={i:users[:1+int(members==25 and i==0)] for i,users in full.items()}
    sites=sorted(group)
    if placement=='pairs':
        assert members==24
        # Twelve sites, including four hubs and eight SR sites.
        sites=sites[:8]+sites[12:16]
        group={i:full[i][:2] for i in sites}
    assert sum(map(len,group.values()))==members
    m.net.members['regional']=group
    for batch in m.traffic.values():
        for p in batch:
            if p.topic=='regional':
                site=m.home[p.sender]
                rank=full[site].index(p.sender)
                if placement=='pairs':
                    site=sites[site%12]
                p.sender=group[site][rank%len(group[site])]
                p.targets=dict(group)


class FastLedger(shared.Ledger):
    """One optional custody retry after an unanswered return opportunity."""
    def send(self,i,radio,up,now,width,sf,ends=None):
        outgoing,reverse=(self.up[i],self.down[i]) if up else (self.down[i],self.up[i])
        outgoing.turn=(self.m,ends[0],sf)
        reverse.return_turn=now+width
        super().send(i,radio,up,now,width,sf,ends)


def when_idle(queue,now,cut,c):
    parcel=pack(queue,now,cut,c)
    if parcel or queue.n or not queue.custody.pending:
        return parcel
    m,board,sf=queue.turn
    if now-m.last_fast.get(board,-H)<60*S:
        return None
    answer=getattr(queue,'return_turn',-1)
    for item in queue.custody.pending.values():
        # The sender can see pending sequence numbers and the calendar.
        # No access to the receiver's decode state or actual erasures.
        if (item.sent<answer<=cut and not getattr(item,'fast_once',False)
                and any(k==t.tr.GROUP and p.topic=='regional' and expire>now
                        for _,k,expire,_,p in item.items)):
            item.fast_once=True
            m.last_fast[board]=now
            m.gc['fast_attempts']+=1
            m.gc['fast_budget_us']+=t.tr.rf(sf,item.size)
            return item
    return None


class Groups:
    def subscribers(self):
        super().subscribers()
        roster(self,self.members,self.placement)

    def install(self):
        super().install()
        self.arrivals=defaultdict(list)
        self.initial={}
        self.gc=Counter()
        self.costs_extra=defaultdict(deque)
        self.expend=Counter()
        self.echo_at={}
        self.last_fast={}
        assert self.adaptive
        self.accepted_local=set()

    def enqueue_dl(self,job,due,priority):
        p=job.post
        if p in self.accepted_local:
            return
        if p.topic=='regional':
            if self.members<104 and p.targets[job.site]==(p.sender,):
                return
            if (self.group_policy=='ack2' and not job.copies
                    and priority==0 and self.enabled[job.site]):
                listeners=[u for u in p.targets[job.site] if u!=p.sender]
                if 0<len(listeners)<=2:
                    for u in listeners:
                        self.gc['local_jobs']+=1
                        local=t.b.Post(p.born,p.sender,'routed',{job.site:(u,)},
                                       -self.gc['local_jobs'],p.expires)
                        local.at_cell=due
                        local.group=p
                        super().enqueue_dl(t.b.Delivery(local,job.site),due,priority)
                    return
            if self.group_policy=='early' and priority==1 and job.copies==3 and self.enabled[job.site]:
                # The normal fourth pass is nine beats after the third.
                # Reuse it in the next beat. Retain gap reports as usual.
                return t.b.Simulation.enqueue_dl(self,job,due,priority)
            if priority==4 and due>=job.end:
                return
        return super().enqueue_dl(job,due,priority)

    def route(self,p,site,targets,now):
        # Use the ordinary receipt uplink. Consume a verified local receipt
        # here instead of sending it across the backbone or to the publisher.
        origin=self.originals.get(p)
        if hasattr(origin,'group'):
            assert p.sender in origin.targets[site] and site==self.home[p.sender]
            self.books[site].pop(origin,None)
            self.outstanding[site].pop(origin,None)
            self.accepted_local.add(origin)
            return
        super().route(p,site,targets,now)

    def extra_copy(self,job):
        if hasattr(job,'parent_copy'):
            return True
        return super().extra_copy(job)

    def down_ready(self,job,now):
        if job.post in self.accepted_local:
            return False
        if hasattr(job,'parent_copy'):
            i=job.site
            # Optional multicast is the last priority and occupies an entire
            # otherwise empty transmission. Never couple a DM to group fade.
            if (now>=job.end or self.chosen or not self.enabled[i]
                    or self.used[i]*2>=self.limits[i] or self.echo_at.get(i)==self.tick
                    or job.parent_copy.copies!=job.stage):
                return False
            history=self.costs_extra[i]
            while history and history[0][0]<=self.tick-361:
                self.expend[i]-=history.popleft()[1]
            role=self.cells[i]['role']
            cost=t.tr.rf(self.frame['down_sf'][role],64)
            if self.expend[i]+cost>LIMIT or self.charge[i]+self.air[i]+cost>H*45//100:
                return False
        return super().down_ready(job,now)

    def receive_down(self,job,pri,now,center,sf,bad,outcomes):
        p=job.post
        if hasattr(p,'group'):
            original=p.group
            self.initial.setdefault((original,job.site),now)
            before=bool(p.heard)
            super().receive_down(job,pri,now,center,sf,bad,outcomes)
            self.gc['unicasts']+=1
            if p.heard and not before:
                assert not original.heard.intersection(p.heard) and len(p.heard)==1
                original.heard.update(p.heard)
                self.arrivals[original].append(now-original.born)
                self.gc['local_made']+=int(p in self.receipts)
                if START<=original.born<END:
                    for sec in (10,30,60):
                        self.group_time['regional'+str(sec)]+=now-original.born<=sec*S
            return
        if p.topic!='regional':
            return super().receive_down(job,pri,now,center,sf,bad,outcomes)
        i=job.site
        before=len(p.heard)
        if not job.copies:
            self.initial[p,i]=now
        super().receive_down(job,pri,now,center,sf,bad,outcomes)
        delta=len(p.heard)-before
        self.arrivals[p].extend([now-p.born]*delta)
        self.gc['regional_tx']+=1
        if hasattr(job,'parent_copy'):
            assert pri==4 and self.echo_at.get(i)!=self.tick and not getattr(self,'secondary',False)
            self.echo_at[i]=self.tick
            cost=t.tr.rf(sf,64)
            self.costs_extra[i].append((self.tick,cost))
            self.expend[i]+=cost
            assert self.expend[i]<=LIMIT
            self.gc['max_extra_us']=max(self.gc['max_extra_us'],self.expend[i])
            self.gc['extra_us']+=cost
            self.gc['extra_tx']+=1
            self.gc['extra_new']+=delta
            return
        if self.group_policy not in ('one','spare') or job.copies not in (1,3):
            return
        if self.group_policy=='one' and job.copies!=3:
            return
        if not self.enabled[i]:
            return
        if job.copies==1:
            due=now+1
            end=(self.tick+1)*B
        else:
            due=(self.tick+1)*B
            end=(self.tick+3)*B
        # Echo of the same sealed post, separate from the maintained gap
        # record. No recursion, synthetic ACK or inspection of RF outcomes.
        # Mark this disposable copy as terminal in the normal four-pass
        # scheduler. The real job keeps its copy count and late appointment.
        assert self.a.copies==4
        extra=t.b.Delivery(p,i,last=now,copies=self.a.copies-1,channel=center)
        extra.parent_copy=job
        extra.stage=job.copies
        extra.end=min(end,p.expires)
        self.enqueue_dl(extra,due,4)


class Small(Groups,ordered.Small):
    recovery_config=RECOVERY


class Wide(Groups,ordered.Wide):
    pass


def measure(m):
    row=d.observe(m)
    c=Counter(row['counts'])
    assert len(m.issued)==m.stats['samples']==416*80 and len(m.landed)==m.stats['sensor_core']
    assert getattr(m,'board_peak',m.peak)<=H//2 and max(m.air_by_board.values())<=2*H
    sig=hashlib.sha256()
    for p in sorted(m.group_offer,key=lambda x:x.born):
        if p.topic!='regional':
            if START<=p.born<END:
                c['other_wanted']+=sum(map(len,p.targets.values()))-(p.sender>=0)
                c['other_done']+=len(p.heard)
            continue
        sig.update(str((p.born,p.sender,p.targets)).encode())
        if not START<=p.born<END:
            continue
        n=sum(map(len,p.targets.values()))-1
        times=m.arrivals[p]
        assert n==m.members-1 and len(times)==len(p.heard)<=n and p.sender not in p.heard
        c['posts']+=1
        for limit in TIMES:
            reached=sum(0<x<=limit*S for x in times)
            c['hear'+str(limit)]+=reached
            c['all'+str(limit)]+=reached==n
        for i,people in p.targets.items():
            count=len(people)-(p.sender in people)
            for limit in (10,60):
                end=p.born+limit*S
                c['up'+str(limit)]+=count*(m.ups.get(p,end+1)<=end)
                c['ready'+str(limit)]+=count*(m.router.ready.get((p,i),end+1)<=end)
                c['first'+str(limit)]+=count*(m.initial.get((p,i),end+1)<=end)
    assert c['posts']*(m.members-1)==c['regional_wanted']
    assert c['hear60']==c['regional60'] and c['hear3600']<=c['regional_heard']
    assert c['all_verified']<=c['all_delivered']<=c['all_planned']
    for u,at in m.issued:
        if START<=at<END:
            c['fresh']+=m.landed.get((u,at),at+H)-at<180*S
    for p in m.alarms:
        if START<=p.born<END:
            c['alarm180']+=m.alarm_done.get(p,p.born+H)-p.born<=180*S
    c['tx_us']=sum(m.air_by_board.values())
    c['client_us']=m.stats['client_us']
    c['peak_us']=getattr(m,'board_peak',m.peak)
    c['boards']=m.test.boards
    c.update(m.gc)
    c['local_ack_ok']=len(m.accepted_local)
    assert c['local_ack_ok']<=c['local_made']<=c['local_jobs']
    assert all(m.receipts[o] not in m.ups for o in m.accepted_local)
    keys=('boards posts regional_wanted all_planned all_delivered all_verified lag_all_proof60 '
          'lag_local_ten lag_remote_ten samples landed alarm_n alarm_done urgent_n urgent_verified '
          'other_wanted other_done fresh alarm180 tx_us client_us peak_us fast_attempts fast_budget_us regional_tx extra_us extra_tx extra_new max_extra_us local_made local_ack_ok unicasts local_jobs '
          'up10 ready10 first10 up60 ready60 first60').split()
    keys+=[prefix+str(k) for prefix in ('hear','all') for k in TIMES]
    return dict(trace=row['trace'],group_trace=sig.hexdigest(),**{k:c[k] for k in keys})


def trial(args):
    plan,graph,level,members,policy,seed,placement=args
    assert policy in POLICIES and plan in PLANS
    cls=Small if plan in shared.PLANS else Wide
    fast=policy=='quick'
    ledger=FastLedger if fast else shared.Ledger
    with patch.object(shared,'Ledger',ledger),patch.object(ordered.service.eq,'Ledger',ledger), \
            patch.dict(t.LOADS,dl.LEVELS),patch.object(lc.load,'demand',d.demand), \
            patch.object(Queue,'next_packet',when_idle if fast else pack),patch.object(cls,'group_policy',policy,create=True), \
            patch.object(cls,'members',members,create=True),patch.object(cls,'placement',placement,create=True):
        if cls is Small:
            spec=replace(shared.PLANS[plan],gather=True)
            with patch.dict(shared.PLANS,{plan:spec}),patch.object(shared,'Packed',cls):
                m=shared.run_model(plan,graph,level,seed)
        else:
            with patch.object(ordered.service.eq,'Expanded',cls):
                m,peer=d.simulate(plan,graph,level,seed)
                assert peer is None
        result=measure(m)
    return dict(plan=plan,graph=graph,load=level,members=members,placement=placement,policy=policy,seed=seed,
                scored_hours=2,run_hours=4,**result,license='CC BY 4.0, Jonathan Yantis')


def check_pairs(rows):
    """Reject mismatched runs before pooling listener and service counts."""
    inputs={}
    keys=set()
    for r in rows:
        key=tuple(r[k] for k in ('load','members','placement','graph','seed','plan','policy'))
        if key in keys:
            raise ValueError(f'Duplicate trial {key}')
        keys.add(key)
        workload=tuple(r[k] for k in ('trace','group_trace','posts','all_planned','regional_wanted',
                                       'samples','alarm_n','urgent_n','other_wanted','scored_hours'))
        signature=(key[0],key[1],key[2],key[4])
        if inputs.setdefault(signature,workload)!=workload:
            raise ValueError(f'Unmatched traffic in {key}')
        n=int(r['members'])-1
        posts=int(r['posts'])
        if posts*n!=int(r['regional_wanted']) or not posts:
            raise ValueError('Sender exclusion or membership mismatch')
        prev=complete=0
        for limit in TIMES:
            received=int(r['hear'+str(limit)])
            everyone=int(r['all'+str(limit)])
            if not (prev<=received<=posts*n and complete<=everyone<=posts
                    and everyone*n<=received<=posts*(n-1)+everyone):
                raise ValueError(f'Inconsistent first receptions in {key}')
            prev,complete=received,everyone
        for fields in [('lag_all_proof60','all_verified','all_delivered','all_planned'),
                       ('fresh','landed','samples'),('alarm180','alarm_done','alarm_n'),
                       ('other_done','other_wanted'),('urgent_verified','urgent_n'),
                       ('local_ack_ok','local_made','local_jobs'),('hear10','first10','ready10','up10'),
                       ('hear60','first60','ready60','up60')]:
            values=[int(r[k]) for k in fields]
            if min(values)<0 or values!=sorted(values):
                raise ValueError(f'Bad counters {fields} in {key}')
        if int(r['max_extra_us'])>LIMIT or int(r['peak_us'])>H//2:
            raise ValueError('TX budget exceeded')


def summarize(rows):
    check_pairs(rows)
    by_config=defaultdict(list)
    for r in rows:
        by_config[tuple(r[k] for k in ('load','plan','members','placement','policy'))].append(r)
    for (load,plan,members,placement,policy),same in sorted(by_config.items()):
        def total(k):
            return sum(int(r[k]) for r in same)
        def pct(key,den):
            return round(100*total(key)/total(den),4) if total(den) else ''
        def seconds(key):
            return round(total(key)/(S*total('run_hours')),4)
        result=dict(load=load,plan=plan,boards=same[0]['boards'],members=members,
                    placement=placement,policy=policy,runs=len(same),
                    seeds=' '.join(sorted(set(str(r['seed']) for r in same))),
                    hours=total('scored_hours'),posts=total('posts'),listeners=total('regional_wanted'))
        for s in TIMES:
            result['reach'+str(s)]=pct('hear'+str(s),'regional_wanted')
            result['all'+str(s)]=pct('all'+str(s),'posts')
        yield dict(result,up10=pct('up10','regional_wanted'),ready10=pct('ready10','regional_wanted'),
                   first10=pct('first10','regional_wanted'),ready60=pct('ready60','regional_wanted'),
                   dm_h=round(total('all_planned')/total('scored_hours'),2),
                   dm10=round(100*(total('lag_local_ten')+total('lag_remote_ten'))/total('all_planned'),4),
                   dm_proof60=pct('lag_all_proof60','all_planned'),proof=pct('all_verified','all_planned'),
                   routine=pct('landed','samples'),fresh=pct('fresh','samples'),
                   critical=pct('alarm180','alarm_n'),critical_dm=pct('urgent_verified','urgent_n'),
                   other_groups=pct('other_done','other_wanted'),
                   local_jobs=total('local_jobs'),local_returned=total('local_ack_ok'),
                   tower_s_h=seconds('tx_us'),client_s_h=seconds('client_us'),
                   extra_s_h=seconds('extra_us'),fast_budget_s_h=seconds('fast_budget_us'),
                   worst_extra_s=max(int(r['max_extra_us']) for r in same)/S,
                   worst_s=max(int(r['peak_us']) for r in same)/S,license=same[0]['license'])


def write_csv(dest,rows):
    with dest.open('x',newline='') as f:
        writer=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    p=argparse.ArgumentParser(prog="simulate.py groups",description=__doc__,
        epilog="base = service calendar, early = advance fourth copy, one = one spare downlink, "
               "spare = up to two, ack2 = local receipts for one or two listeners, quick = idle link retry")
    p.add_argument('output',type=Path,help='new CSV for individual runs')
    p.add_argument('--summary',type=Path,help='also save pooled rates')
    p.add_argument('--placement',choices=('spread','pairs'),default='spread')
    p.add_argument('--plans',nargs='+',choices=PLANS,default=['range4'])
    p.add_argument('--graphs',nargs='+',choices=dl.GRAPHS,default=['ring'])
    p.add_argument('--loads',nargs='+',choices=tuple(dl.LEVELS)[:12],default=['eighth'])
    p.add_argument('--members',nargs='+',type=int,choices=(24,25,104),default=[24,104],
                   help='group members including the author, 104 matches the website')
    p.add_argument('--policies',nargs='+',choices=POLICIES,default=['base','early','spare'])
    p.add_argument('--seeds',type=int,nargs='+',default=ordered.service.SEEDS[:1])
    p.add_argument('--workers',type=int,default=4)
    a=p.parse_args(argv)
    if a.placement=='pairs' and a.members!=[24]:
        p.error('Use --members 24 for pairs')
    if not __debug__ or a.workers<=0:
        p.error('Positive worker count and assertions required')
    if a.output.exists() or (a.summary and (a.summary.exists() or a.output.resolve()==a.summary.resolve())):
        p.error('Choose distinct new output files')
    jobs=[(plan,g,l,n,policy,seed,a.placement) for seed in a.seeds for l in a.loads for g in a.graphs
          for plan in a.plans for n in a.members for policy in a.policies]
    if len(set(jobs))!=len(jobs):
        p.error('Select each option once')
    if not a.output.parent.is_dir() or (a.summary and not a.summary.parent.is_dir()):
        p.error('Output directories must exist')
    with Pool(min(a.workers,len(jobs)),maxtasksperchild=8) as pool:
        rows=pool.map(trial,jobs,chunksize=1)
    result=list(summarize(rows))
    write_csv(a.output,rows)
    if a.summary:
        write_csv(a.summary,result)
    print('Plan      Load    Members Policy   Reach 10s   60s    All 60s  DM proof  Extra DL s/h')
    for r in result:
        print(f"{r['plan']:<9} {r['load']:<8} {r['members']:>5}  {r['policy']:<8} "
              f"{r['reach10']:>6.2f}% {r['reach60']:>6.2f}% {r['all60']:>7.2f}% "
              f"{r['proof']:>8.2f}% {r['extra_s_h']:>10.2f}")
    print('All 60s = every listener heard the post within one minute. DM proof requires a receipt at the sender.')
    print('Extra DL counts optional multicast downlinks only. Summary CSV includes all tower and client TX.')


if __name__=='__main__':
    main()
