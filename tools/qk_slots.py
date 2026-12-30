#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Spend bounded QK grant savings in a serialized branch. Offline simulation."""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass
import json
from pathlib import Path
import sys

import qk_beats as b
import qk_conversations as conv
import qk_control as ctl

GUARD = 30000
END = 9700000
LAYOUT = conv.CASES['double']
SEEDS = ctl.SEEDS+(1953,2492,3781,9440)


@dataclass(frozen=True)
class Policy:
    pack: bool = True
    tail: bool = False
    short: bool = False
    recover: bool = False
    boost: bool = False
    reach: bool = False
    early: bool = False
    spaced: bool = False
    pace: bool = False
    cover: bool = False
    marginal: bool = False


PLANS = {
    'base': Policy(pack=False),
    'pack': Policy(),
    'tail': Policy(pack=False,tail=True),
    'short': Policy(short=True),
    'chat': Policy(tail=True,short=True),
    'vacant': Policy(pack=False,recover=True),
    'repair': Policy(recover=True,boost=True,reach=True),
    'mix': Policy(tail=True,recover=True,boost=True),
    'early': Policy(pack=False,early=True),
    'flow': Policy(tail=True,recover=True,boost=True,early=True),
    'spread': Policy(tail=True,recover=True,boost=True,early=True,spaced=True),
    'pace': Policy(pack=False,pace=True),
    'steady': Policy(tail=True,recover=True,boost=True,pace=True),
    'safe': Policy(tail=True,recover=True,boost=True,pace=True,spaced=True),
    'busy': Policy(tail=True,short=True,recover=True,pace=True),
    'balance': Policy(short=True,recover=True,boost=True,pace=True),
    'protect': Policy(short=True,recover=True,boost=True,pace=True,cover=True),
    'strong': Policy(recover=True,boost=True,reach=True,pace=True,cover=True),
    'prior': Policy(pack=False,recover=True,boost=True,pace=True,cover=True),
    'direct': Policy(recover=True,boost=True,reach=True,pace=True),
    'focused': Policy(recover=True,boost=True,reach=True,pace=True,marginal=True),
    'fixed': Policy(pack=False,recover=True,boost=True,pace=True,marginal=True),
}


@dataclass(frozen=True)
class Expanded(conv.Layout):
    extra: int = 0

    @property
    def lengths(self):
        return super().lengths[:-1]+(b.q.rf(7,self.extra)+GUARD,)


def build(plan,phase):
    """One of 18 deterministic beat shapes, shared across the entire branch."""
    events,f = conv.timeline(LAYOUT)
    compact = plan.pack and phase%6!=0
    management = phase not in b.ROWS
    budgets = dict(f['grant_us'])
    if compact:
        for r in b.ROLES:
            length = ctl.compact_bytes(r,[12 if r=='SR' else 3]*4)
            budgets[r] = b.q.rf(f['grant_sf'][r],length)
    start = max(1200000,460000+3*90000+sum(budgets.values()))
    # The two additional slots are open only. The six original lease indices
    # and all DL selector counts stay fixed even across the full refresh.
    extras = (72 if compact and plan.short else 0,112 if plan.tail else 0,0)
    recovery = dict(SR=5,MR=7,LR=9)
    if plan.boost and (compact or not plan.tail):
        recovery.update(SR=7,MR=8)
    if plan.reach and compact:
        recovery.update(SR=8,MR=9)
    t = start
    out,waves,parcels = [],[],{}
    for k,r,at,n,w in events:
        if k=='W':
            size = extras[len(waves)]
            waves.append(t)
            if size:
                w += b.q.rf(7,size)+GUARD
        if k=='P' and plan.recover and not management:
            # Split off position zero. An owner moved to fallback creates
            # a static vacancy, no sensing or inspection of a remote queue.
            length = max(w,b.q.rf(recovery[r],88)+GUARD)
            out.append(('S',r,t,1,length))
            n -= 1
            t += length
        if k=='R':
            parcels[t] = f['parcel_bytes'][at]
        out.append((k,r,t,n,w))
        t += n*w
    if t>END or len(waves)!=3 or len(parcels)!=8:
        raise ValueError(f'invalid schedule ending at {t}')
    # Validate both complete paths including IP, BLE and the next beat.
    turns = [(r,at,at+w) for k,r,at,n,w in out if k=='R']
    assert [r for r,_,_ in turns]==['SR>','LR>','<LR','<SR']*2
    for j in (0,4):
        for k,delay in enumerate((28000,100000,28000)):
            assert turns[j+k+1][1]-turns[j+k][2]>=delay
    slack = {}
    for role in ('SR','LR'):
        uses = [(a-28000,z) if r.endswith('>') else (a,z+28000)
                for r,a,z in turns if r.strip('<>')==role]
        slack[role] = min(y[0]-x[1] for x,y in zip(uses,uses[1:]))
        assert slack[role]>=0 and uses[0][0]>=0 and uses[-1][1]<=b.BEAT
    f.update(start_us=start,close_us=t,min_channel_gap_us=19800000-t,ble_slack_us=slack,
             parcel_bytes=parcels,sr_wave_us=waves,grant_budget_us=budgets,extra_bytes=extras,
             catchup_sf=recovery)
    return out,f


class Slots(ctl.Control):
    def build_shapes(self):
        return [build(self.scheme,i) for i in range(18)]

    def setup(self,name,burst,loss=.05):
        if self.layout!=LAYOUT or self.guard!=GUARD or self.a.ble_Bps!=conv.FAST_BPS:
            raise ValueError('requires the double relay plan with 30 ms guards and 8,000 B/s BLE')
        self.configure('quiet',burst,6,loss,6)
        self.scheme = PLANS[name]
        self.shapes = self.build_shapes()
        self.windows = {0:LAYOUT}
        for size in (72,112):
            self.windows[size] = Expanded(**dict(vars(LAYOUT),fast=LAYOUT.fast+1),extra=size)
        return self

    def prepare(self,beat):
        self.events,self.frame = self.shapes[beat]
        super().prepare(beat)
        self.dual = set()
        if self.scheme.pace:
            for i,assigned in self.allocated.items():
                # Keep the open map stable during a sustained crowd, including
                # a few quiet or unsuccessful beats. Only decoded users count.
                if assigned and sum(self.tick-self.last[u]<=12 for u in self.users[i])>9:
                    assigned.clear()
                self.dual.update(u for u in assigned if u in self.primary)
        self.zero = {}
        if self.scheme.recover and beat in b.ROWS:
            for i,row in enumerate(self.primaries):
                self.zero[i] = row.pop(0)

    def catchup(self,i,now,width):
        role = self.cells[i]['role']
        owner = self.zero[i]
        if owner not in self.reserve:
            if self.records[owner] or owner in self.pending[i] and self.clean(owner):
                self.upload(owner,now,width,primary=True)
            return
        assert owner in self.rescue[i]
        self.stats['vacancies'] += 1
        if self.tick<self.first+9:
            return
        row = b.ROWS[(self.tick-9)%18]
        u = self.users[i][row*b.PRIMARY[role]]
        # Only use the half-epoch offset for an unserved sensor backlog.
        # Pending users remain on the ordinary chat and feedback paths.
        if not self.records[u] or u in self.pending[i] or u in self.tried or u in self.held:
            return
        assert u not in self.primary and u not in self.fallback and not self.source[u]
        if self.hears(u):
            self.stats['catchup_tx'] += 1
            before = len(self.records[u])
            self.upload(u,now,width,primary=True,express_sf=self.frame['catchup_sf'][role])
            self.stats['catchup_collected'] += before-len(self.records[u])

    def wave(self,i,now,n,width,occupied):
        index = self.frame['sr_wave_us'].index(now%b.BEAT)
        size = self.frame['extra_bytes'][index]
        self.layout = self.windows[size]
        assert width==sum(self.layout.lengths)
        if size:
            self.stats['extra_slots'] += 1
            self.extra_time = now+sum(LAYOUT.lengths)
        else:
            self.extra_time = None
        try:
            super().wave(i,now,n,width,occupied)
        finally:
            self.extra_time = None
            self.layout = LAYOUT

    def wave_blocked(self,u):
        return u not in self.dual and super().wave_blocked(u)

    def upload(self,u,now,width,**kwargs):
        if u in self.dual and kwargs.get('primary'):
            # The ordinary sensor position remains available. Reserve the
            # ninth non-QK center for it, outside the three leased centers.
            kwargs['sensor_only'] = True
            center = b.profiles.fixture_schedule(self.home[u]).slots(self.tick)[9]
            assert center not in self.used_centers[u]
            self.used_centers[u].add(center)
            self.stats['dual_readings'] += bool(self.records[u])
        extra = now==getattr(self,'extra_time',None)
        if extra:
            self.stats['extra_attempts'] += 1
            self.stats['extra_collisions'] += kwargs.get('collision',False)
            posts = len(self.source[u])
        super().upload(u,now,width,**kwargs)
        if (self.scheme.pace and self.cells[self.home[u]]['role']=='SR' and
                not kwargs.get('primary') and self.fail[u]):
            # Still wait for the next map. Avoid an eight-beat stall after
            # repeated collisions. Draw a random retry window next time.
            self.retry[u] = min(self.retry[u],self.tick+(1 if self.fail[u]<3 else 2))
        if extra:
            self.stats['extra_posts'] += posts-len(self.source[u])

    def open_position(self,plan,u,assigned,index,open_slots):
        if self.scheme.pace:
            if self.fail[u] and index==0:
                self.defer[u] = self.contend.randrange(plan.waves)
            if index<self.defer.get(u,0):
                return None
            if self.radio.estimate[u]<6 or self.fail[u]>=2:
                return self.contend.choice([j for j in open_slots if j<plan.edge])
            return self.contend.choice(open_slots)
        if not self.scheme.early:
            return super().open_position(plan,u,assigned,index,open_slots)
        # Take the first ready window. Protect one open SF8 position for
        # marginal senders, allow strong ones to use the other SF8 positions.
        edge = [j for j in open_slots if j<plan.edge]
        if self.radio.estimate[u]<6 or self.fail[u]>=2:
            return self.contend.choice(edge)
        return self.contend.choice([j for j in open_slots if j!=edge[0]])

    def extra_copy(self,d):
        if self.scheme.cover and d.post.topic in ('local','routed'):
            u = d.post.targets[d.site][0]
            if self.radio.estimate[u]<10:
                if d.copies==1 and super().extra_copy(d):
                    return True
                if d.copies in (1,2):
                    self.stats['guard_copies'] += 1
                    self.enqueue_dl(d,(self.tick+(1 if d.copies==1 else 12))*b.BEAT,1)
                    return True
        if (self.scheme.spaced or self.scheme.marginal) and self.cells[d.site]['role']=='SR' and d.copies==2:
            p = d.post
            if (self.scheme.spaced and p.topic=='regional') or (p.topic in ('local','routed') and
                                       self.radio.estimate[p.targets[d.site][0]]<6):
                self.stats['later_sr'] += 1
                self.enqueue_dl(d,(self.tick+12)*b.BEAT,1)
                return True
        return super().extra_copy(d)

    def collected(self,reading,site,now):
        u,born = reading
        if site in self.bridge.hubs and self.radio.tier[u]=='weak' and now-born<b.EPOCH:
            self.stats['weak_fresh'] += 1
        super().collected(reading,site,now)


def trial(workload,name,seed,burst,loss=.05):
    sim = conv.scenario(workload,'double',seed,simulation=Slots).setup(name,burst,loss)
    r = conv.measure(sim)
    r.update(policy=name,burst=burst,period=6,heartbeat=6,costs=dict(sim.grant_cost),
             waits=dict(sim.waits),weak_count=len(sim.weak))
    # Report a complete worst-case shape instead of the arbitrary final beat.
    r['frame'] = max((f for _,f in sim.shapes),key=lambda f:f['close_us'])
    for key in ('weak_private','local','routed','regional'):
        lat = sim.weak_private if key=='weak_private' else sim.lat[key]
        r['counts'][key+'_in10'] = sum(x<=b.BEAT for x in lat)
    return r


def combine(workload,records):
    records = [dict(r,costs={int(k):v for k,v in r['costs'].items()}) for r in records]
    out = ctl.combine(workload,records)
    c = conv.combine(workload,'double',records)
    out.update({k:v for k,v in c.items() if k not in out and k!='layout'})
    stats = Counter()
    for r in records:
        stats.update(r['counts'])
    for key in ('vacancies','catchup_tx','catchup_collected','extra_slots','extra_attempts',
                'extra_collisions','extra_posts','later_sr','guard_copies','dual_readings',
                'weak_fresh','weak_private_in10',
                'regional_in10'):
        out[key] = stats[key]
    out['weak_sensor_fresh_pct'] = b.pct(stats['weak_fresh'],out['weak_sensor_wanted'])
    out['weak_private_10_pct'] = b.pct(stats['weak_private_in10'],out['weak_private_wanted'])
    for field in ('wanted','delivered','in10'):
        out['private_'+field] = (stats['local_in10']+stats['routed_in10'] if field=='in10'
                                 else c['network_local_'+field]+c['routed_'+field])
    out['private_10_pct'] = b.pct(out['private_in10'],out['private_wanted'])
    out['private_pct'] = b.pct(out['private_delivered'],out['private_wanted'])
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('workload',choices=('hot','dense','wide','cross'))
    p.add_argument('--plans',choices=PLANS,nargs='+',default=['base','chat','pace','fixed','focused'])
    p.add_argument('--seeds',type=int,nargs='+',default=ctl.SEEDS)
    p.add_argument('--burst',type=int,choices=range(19),default=6)
    p.add_argument('--loss',type=float,default=.05)
    p.add_argument('--save',type=Path)
    p.add_argument('--read',type=Path)
    a = p.parse_args()
    if a.save and a.read or not 0<=a.loss<=1 or len(set(a.seeds))!=len(a.seeds):
        p.error('use one of --read/--save, valid loss and unique seeds')
    if a.save:
        a.save.mkdir(parents=True,exist_ok=True)
    writer = None
    for name in a.plans:
        runs = []
        for seed in a.seeds:
            key = f'{a.workload}-{a.burst}-{a.loss}-{name}-{seed}.json'
            if a.read:
                r = json.loads((a.read/key).read_text())
                cfg = r['settings'][0]
                if (cfg['seed'],cfg['trunk_loss'],r['policy'],r['burst'],r['heartbeat'],r['period'])!=(
                        seed,a.loss,name,a.burst,6,6):
                    p.error('mismatched trial '+key)
            else:
                r = trial(a.workload,name,seed,a.burst,a.loss)
                if a.save:
                    with (a.save/key).open('x') as f:
                        json.dump(r,f,separators=(',',':'))
            runs.append(r)
        row = combine(a.workload,runs)
        if not writer:
            writer = csv.DictWriter(sys.stdout,fieldnames=list(row))
            writer.writeheader()
        writer.writerow(row)
        sys.stdout.flush()


if __name__=='__main__':
    main()
