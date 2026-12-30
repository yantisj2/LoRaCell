#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Paired QK control study with signed snapshots, missed grants and relay custody."""
import argparse
from collections import Counter, defaultdict, deque
import csv
from dataclasses import dataclass
import heapq
import json
import math
from pathlib import Path
import random
import sys

import qk_beats as b
import qk_conversations as conv
import qk_spend

PERIODS = (1,3,6,9,18,36)
FULL = dict(SR=160,MR=128,LR=128)
SEEDS = qk_spend.SEEDS
WINDOW = 8


def compact_bytes(role,history):
    """Authenticated current map, never an edit to the last beat's map."""
    count = 12 if role=='SR' else 3
    if len(history)!=4 or any(not 0<=n<=count for n in history):
        raise ValueError('invalid private selector count')
    # 64 signature, 16 group AEAD tag, 16 common, fixed-width lease IDs,
    # four 4-bit counts and dense 8-bit local selectors in transmission order.
    size = 64+16+16+(6 if role=='SR' else 1)+2+sum(history)
    assert size<=FULL[role]
    return size


def usable(cached,context,full,verified,current,admitted):
    """Only an authenticated full schedule can install changed plan contents."""
    if not (admitted and current and verified):
        return False
    return full or cached==context


@dataclass
class Parcel:
    seq: int
    items: list
    size: int
    sent: int
    received: int = -1


class Custody:
    """Model a selective ACK window per directed edge.

    Receiver knowledge is used only to generate a return status or to
    deduplicate. A sender can remove a parcel only after a decoded ACK.
    """
    def __init__(self):
        self.seq = 0
        self.pending = {}
        self.last_tx = None
        self.dirty = False

    def insert(self,items,size,now):
        if self.pending and self.seq-min(self.pending)>=WINDOW:
            raise ValueError('full custody window')
        p = Parcel(self.seq,items,size,now)
        self.pending[self.seq] = p
        self.seq += 1
        return p

    def due(self,cutoff):
        return next((p for p in self.pending.values() if cutoff-p.sent>=2*b.BEAT),None)

    def report(self,cutoff):
        return [k for k,p in self.pending.items() if 0<=p.received<=cutoff]

    def hear(self,p,ready):
        self.dirty = True
        if p.received>=0:
            return False
        p.received = ready
        return True

    def confirm(self,seqs):
        for k in seqs:
            assert self.pending[k].received>=0
            del self.pending[k]


class Control(conv.Conversation):
    def configure(self,policy,burst,heartbeat,loss,period,chain=False):
        self.a.trunk_loss = loss
        self.policy,self.burst,self.heartbeat,self.period = policy,burst,heartbeat,period
        self.chain = chain
        self.peer = {e:Custody() for e in self.links}
        self.hist = [deque([0]*4,maxlen=4) for _ in self.cells]
        self.private = Counter()
        self.weak = [u for u in range(self.n) if self.radio.tier[u]=='weak']
        self.forced = set()
        self.rx_only = set()
        self.weak_rng = random.Random(self.a.seed+94444)
        self.path_noise = random.Random(self.a.seed+94445)
        self.recovery = {}
        self.waits = defaultdict(list)
        # IDs here denote the current authenticated context at each site.
        # Admission supplied the static layout before the run.
        self.cached = list(self.home)
        self.turns = Counter()
        self.grant_cost = Counter()
        self.grant_full = {role:b.q.rf(self.frame['grant_sf'][role],size) for role,size in FULL.items()}
        self.online = set()
        self.repeat_status = Counter()
        return self

    def compact_size(self,site,role):
        return compact_bytes(role,self.hist[site])

    def tx(self,site,us,key):
        if key=='grant':
            role = self.cells[site]['role']
            sf = self.frame['grant_sf'][role]
            assert us==self.grant_full[role]
            mini = b.q.rf(sf,self.compact_size(site,role))
            for interval in PERIODS:
                self.grant_cost[interval] += us if self.tick%interval==0 else mini
            if self.tick%self.period:
                us = mini
        super().tx(site,us,key)

    def receive_down(self,d,pri,t,center,sf,bad,outcomes):
        if d.post.topic in ('local','routed'):
            self.private[d.site] += 1
        super().receive_down(d,pri,t,center,sf,bad,outcomes)

    def prepare(self,beat):
        for site,h in enumerate(self.hist):
            h.append(self.private[site])
        self.private.clear()
        self.turns.clear()
        super().prepare(beat)
        self.rx_only.clear()
        self.forced.clear()
        self.online.clear()
        # One synchronized loss event per half-hour, including a full grant.
        # Preserve 90 beats to observe recovery from the last disruption.
        t = self.tick-self.first
        pos = (t-90)%180
        forced = self.burst and t>=90 and pos<self.burst
        if self.burst and t>=90 and pos==0:
            self.stats['challenges'] += len(self.weak)
            for u in self.weak:
                self.recovery[u] = [self.tick+self.burst,False]
                if self.policy=='reload':
                    self.cached[u] = None  # layout lost, same valid admission
        # Independent control noise stream. Advance the same shadow traces even
        # when the policy blocks a client. Weak clients monitor every grant.
        saved,self.radio.noise = self.radio.noise,self.path_noise
        for u in self.weak:
            ok = self.radio.can_schedule(u)
            timed = self.radio.no_timing[u]!=self.tick
            if not timed:
                role = self.cells[self.home[u]]['role']
                ok = self.radio.pass_rf(u,self.frame['grant_sf'][role],False)
            decoded = self.weak_rng.random()>=self.a.control_loss and ok and not forced
            if forced:
                self.forced.add(u)
            full = self.tick%self.period==0
            context = self.home[u]
            valid = usable(self.cached[u],context,full,decoded,True,True)
            if full and valid:
                self.cached[u] = context
            elif self.chain and not valid:
                self.cached[u] = None
            self.stats['decoded_blocked'] += decoded and not valid
            self.stats['weak_decoded'] += decoded
            self.stats['weak_eligible'] += valid and timed
            self.seen[u] = self.tick
            self.heard[u] = valid and timed
            if valid and not timed:
                self.rx_only.add(u)
            if valid and timed:
                self.online.add(u)
            if valid and u in self.recovery:
                progress = self.recovery[u]
                if not progress[1]:
                    self.waits['rx'].append(self.tick-progress[0])
                    progress[1] = True
                if timed:
                    self.waits['tx'].append(self.tick-progress[0])
                    del self.recovery[u]
        self.radio.noise = saved

    def receives(self,u):
        if self.radio.tier[u]=='weak':
            return self.heard[u] or u in self.rx_only
        return super().receives(u)

    def audit(self,u):
        if self.radio.tier[u]=='weak':
            assert self.seen[u]==self.tick and self.heard[u] and u in self.online and u not in self.forced
            self.stats['audited'] += 1

    def upload(self,u,*args,**kwargs):
        if self.hears(u):
            self.audit(u)
        return super().upload(u,*args,**kwargs)

    def leased_batch(self,u,*args):
        self.audit(u)
        return super().leased_batch(u,*args)

    def parcel(self,edge,start,cutoff):
        link = self.peer[edge]
        retry = link.due(cutoff)
        if retry:
            retry.sent = start
            self.stats['retries'] += 1
            return retry
        if link.pending and link.seq-min(link.pending)>=WINDOW:
            self.stats['window_full'] += 1
            return None
        q = self.links[edge]
        waiting = []
        while q and q[0][0]<=cutoff:
            rec = heapq.heappop(q)
            if rec[3]>start:
                waiting.append(rec)
            else:
                self.stats['relay_expiry'] += 1
        waiting.sort(key=lambda x:(not x[2],x[0],x[1]))
        size,items = 24,[]
        for rec in waiting:
            length = 48 if rec[2] else 24
            if size+length<=216:
                items.append(rec)
                size += length
            else:
                heapq.heappush(q,rec)
        return link.insert(items,size,start) if items else None

    def trunk(self,role,start,width):
        up = role.endswith('>')
        child_role = role.strip('<>')
        sf = b.SF[child_role]
        stage = math.ceil(224*b.SECOND/self.a.ble_Bps)
        cutoff = start-stage if up else start
        ready = start+width+(0 if up else stage)
        assert self.frame['parcel_bytes'][start%b.BEAT]==216
        for child in self.sites[child_role]:
            parent = self.bridge.parent[child]
            edge = (child,parent) if up else (parent,child)
            forward,reverse = self.peer[edge],self.peer[edge[::-1]]
            self.turns[edge] += 1
            batch = self.parcel(edge,start,cutoff)
            # One potential loss per RF opportunity, even when silent.
            lost = self.link.random()<self.a.trunk_loss
            acks = reverse.report(cutoff)
            heartbeat = forward.last_tx is None or self.tick-forward.last_tx>=self.heartbeat
            pending = reverse.dirty and bool(acks)
            due = self.repeat_status[edge]>0 or (pending and (
                self.policy in ('ack','echo','quiet','reload') or self.turns[edge]==2))
            if not batch and self.policy!='all' and not due and not heartbeat:
                self.stats['muted'] += 1
                self.stats['muted_us'] += b.q.rf(sf,24)
                continue
            forward.last_tx = self.tick
            if self.repeat_status[edge]:
                self.repeat_status[edge] -= 1
            if pending:
                reverse.dirty = False
                # Count opportunities, including piggybacks, with no knowledge
                # of whether the remote sender heard this status.
                if self.policy in ('echo','quiet'):
                    self.repeat_status[edge] = 1 if self.policy=='echo' else 3
            if not batch:
                self.stats['empty'] += 1
                self.stats['empty_us'] += b.q.rf(sf,24)
                self.stats['empty_ack' if pending else 'empty_other'] += 1
            size = batch.size if batch else 24
            us = b.q.rf(sf,size)
            assert us+self.guard<=width
            self.tx(edge[0],us,'relay')
            if lost:
                self.stats['lost_ack_frames'] += bool(acks)
                self.stats['parcel_loss'] += bool(batch)
                continue
            reverse.confirm(acks)
            self.stats['confirmed'] += len(acks)
            if not batch:
                continue
            if not forward.hear(batch,ready):
                self.stats['duplicate_parcels'] += 1
                continue
            self.stats['accepted'] += 1
            for _,_,chat,expiry,body in batch.items:
                if ready>=min(expiry,self.stop*b.BEAT):
                    self.stats['relay_late'] += 1
                elif chat:
                    self.route(body[0],edge[1],body[1],ready)
                else:
                    self.collected(body,edge[1],ready)

    def summary(self):
        super().summary()
        for link in self.peer.values():
            self.stats['pending_ack'] += sum(p.received>=0 for p in link.pending.values())
            self.stats['pending_data'] += sum(p.received<0 for p in link.pending.values())
        assert self.stats['confirmed']+self.stats['pending_ack']==self.stats['accepted']
        assert self.stats['grant_us']==self.grant_cost[self.period]
        return self


def trial(workload,seed,mode,burst,heartbeat,loss,period):
    sim = conv.scenario(workload,'double',seed,simulation=Control)
    policy = {'reference':'all','signed':'all','chain':'ack'}.get(mode,mode)
    sim.configure(policy,burst,heartbeat,loss,1 if mode=='reference' else period,mode=='chain')
    r = conv.measure(sim)
    r['costs'] = dict(sim.grant_cost)
    r['waits'] = dict(sim.waits)
    r['weak_count'] = len(sim.weak)
    r['policy'] = mode
    r['burst'] = burst
    r['heartbeat'] = heartbeat
    r['period'] = sim.period
    return r


def combine(workload,records):
    first = records[0]
    c = conv.combine(workload,'double',records)
    hours = c['hours']
    scale = 24*hours*b.SECOND
    stats = Counter()
    for r in records:
        stats.update(r['counts'])
    out = dict(workload=workload,policy=first['policy'],burst=first['burst'],period=first['period'],
               heartbeat=first['heartbeat'],loss=first['settings'][0]['trunk_loss'],
               hours=hours,seeds=c['seeds'],weak=sum(r['weak_count'] for r in records))
    for k in ('grant','relay','empty','muted','down','page','mgmt','client'):
        out[k+'_s'] = round(stats[k+'_us']/scale,5)
    out['grant_saved_s'] = round(sum(r['costs'][1] for r in records)/scale-out['grant_s'],5)
    out['site_s'] = round(sum(stats[k+'_us'] for k in ('grant','relay','down','page','mgmt'))/scale,5)
    out['peak_s'] = round(c['peak_site_s'],3)
    for interval in PERIODS:
        out['grant_every_'+str(interval)] = round(sum(r['costs'][interval] for r in records)/scale,5)
    for k in ('venue_pct','venue_within_10','venue_within_60','venue_p95','venue_wanted',
              'weak_private_pct','weak_private_wanted','weak_group_pct','weak_group_wanted',
              'weak_sensor_pct','weak_sensor_wanted','sensor_pct','regional_pct','routed_pct',
              'regional_wanted','sensor_wanted','complete_hour_pct','source_overflow','relay_reading_drop'):
        out[k] = c[k]
    for k in ('empty','muted','empty_ack','empty_other','confirmed','pending_ack','pending_data',
              'accepted','lost_ack_frames','retries','duplicate_parcels','parcel_loss','window_full',
              'relay_chat_drop','relay_late','audited','weak_decoded','weak_eligible','decoded_blocked','challenges'):
        out[k] = stats[k]
    for kind in ('rx','tx'):
        waits = sorted(n for r in records for n in r['waits'].get(kind,()))
        out[kind+'_missed'] = stats['challenges']-len(waits)
        out[kind+'_first_pct'] = b.pct(waits.count(0),stats['challenges'])
        for n in (50,95,99):
            rank = math.ceil(stats['challenges']*n/100)
            out[kind+'_p'+str(n)+'_extra_s'] = waits[rank-1]*10 if 0<rank<=len(waits) else None
    out['license'] = 'CC BY 4.0, Jonathan Yantis'
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('workload',choices=('hot','dense','cross','wide'))
    p.add_argument('--seeds',type=int,nargs='+',default=list(SEEDS))
    p.add_argument('--policies',nargs='+',choices=('reference','signed','ack','echo','quiet','batch','chain','reload'),
                   default=['reference','signed','quiet','ack','echo','batch','chain'])
    p.add_argument('--bursts',type=int,nargs='+',default=[0,6])
    p.add_argument('--period',type=int,choices=PERIODS,default=6)
    p.add_argument('--heartbeat',type=int,default=6)
    p.add_argument('--loss',type=float,default=.05)
    files = p.add_mutually_exclusive_group()
    files.add_argument('--save',type=Path)
    files.add_argument('--read',type=Path,help='summarize previously saved runs')
    a = p.parse_args()
    if any(not 0<=n<=72 for n in a.bursts) or a.heartbeat<1 or not 0<=a.loss<=1:
        p.error('invalid burst, heartbeat or loss')
    if a.save:
        a.save.mkdir(parents=True,exist_ok=True)
    writer = None
    for n in a.bursts:
        for mode in a.policies:
            rows = []
            for seed in a.seeds:
                name = f'{a.workload}-{mode}-{n}-{seed}-{a.period}-{a.heartbeat}-{a.loss:g}.json'
                if a.read:
                    r = json.loads((a.read/name).read_text())
                    cfg = r['settings'][0]
                    if (cfg['seed'],cfg['trunk_loss'],r['policy'],r['burst'],r['heartbeat'],r['period'])!=(
                            seed,a.loss,mode,n,a.heartbeat,1 if mode=='reference' else a.period):
                        p.error('mismatched run '+name)
                    r['costs'] = {int(k):v for k,v in r['costs'].items()}
                    rows.append(r)
                    continue
                r = trial(a.workload,seed,mode,n,a.heartbeat,a.loss,a.period)
                if a.save:
                    with (a.save/name).open('x') as stream:
                        json.dump(r,stream)
                rows.append(r)
            row = combine(a.workload,rows)
            if not writer:
                writer = csv.DictWriter(sys.stdout,fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            sys.stdout.flush()


if __name__=='__main__':
    main()
