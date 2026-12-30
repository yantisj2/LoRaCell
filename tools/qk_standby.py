#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""30 s standby with private activity timers on the full QK traffic and relay scheduler."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import random

import qk_idle as idle
import qk_slots as s
from qk_slots import b,conv

PRIVATE = ('local','routed')
# Timer codes select (initial, two-way) in whole ten-second beats.
ADAPTIVE = {-2:(4,12),-3:(6,18),-4:(9,18),-5:(9,18)}
SELECTED_TIMER = -4  # Nine beats initially, eighteen on reciprocal private activity.
WORKLOADS = ('hot','dense','wide','cross','pairs','remote','pauses')


def target(d):
    return d.post.targets[d.site][0]


def subscribers(sim):
    return {u for g in list(sim.net.members.values())+list(sim.net.events)
            for members in g.values() for u in members}


def exchanges(sim,remote,long_pauses=False):
    """Replay the venue offer count as overlapping open-loop six-post exchanges."""
    rng = random.Random(sim.a.seed+190391)
    live = subscribers(sim)
    venue = sim.net.tracker.venue
    dest = sim.sites['SR'][-1] if remote else venue
    left,right = [[u for u in sim.users[i] if u not in live and sim.radio.original[u]==i]
                  for i in (venue,dest)]
    posts = []
    for tick,batch in sim.traffic.items():
        for p in list(batch):
            if sim.venue_offer(p):
                posts.append(p)
                batch.remove(p)
    # The same offers in each variant, including replies to lost messages.
    # Keep the last dialogue inside the two-hour surge.
    first,last = 18*3600*b.SECOND,20*3600*b.SECOND
    sim.opener = set()
    for j in range(0,len(posts),6):
        a = rng.choice(left)
        peer = rng.choice([u for u in right if u!=a])
        group = posts[j:j+6]
        sim.opener.add(group[0].serial)
        offsets = [0]
        gaps = (5,10,20,30,60,90,120,180) if long_pauses else (5,10,15,20,30,45,60,90)
        for k in range(1,len(group)):
            offsets.append(offsets[-1]+rng.choice(gaps)*b.SECOND)
        start = rng.randrange(first,last-offsets[-1])
        for p,offset in zip(group,offsets):
            p.sender = a
            p.targets = {sim.home[peer]:(peer,)}
            p.topic = 'routed' if remote else 'local'
            p.born = start+offset
            p.expires = p.born+3600*b.SECOND
            sim.traffic[p.born//b.BEAT].append(p)
            a,peer = peer,a
    # Restore sequence locality for compressed gap masks.
    first_posts = {p for p in posts if p.serial in sim.opener}
    for n,p in enumerate(sorted((p for batch in sim.traffic.values() for p in batch),
                               key=lambda p:(p.born,p.serial)),1):
        p.serial = n
    sim.opener = {p.serial for p in first_posts}
    sim.dialogue = set(posts)


class Standby(s.Slots):
    def start(self,timer,burst,mode='mask'):
        if timer not in ADAPTIVE and timer!=-1 and (timer<0 or timer%10):
            raise ValueError('timer must use complete beats')
        self.setup('focused',burst)
        self.timer = timer
        self.hold,self.long_hold = ADAPTIVE.get(timer,(max(timer//10,0),0))
        self.directions = {}
        self.mode = mode
        self.live = subscribers(self)
        self.clients = set(range(self.n))-self.live
        self.always = set(range(self.n)) if timer==-1 else self.live
        self.by_role = {r:{u for i in sites for u in self.users[i]} & self.clients
                        for r,sites in self.sites.items()}
        self.phase = idle.offsets(self,3,random.Random(self.a.seed+72012),True)
        self.poll = [{u for u in self.clients if self.phase[u]==k} for k in range(3)]
        self.buckets = defaultdict(set)
        self.bucket = {}
        for i,seats in enumerate(self.users):
            idle.selection_capacity(self.cells[i]['role'])
            for j,u in enumerate(seats):
                self.bucket[u] = j%7
                if u in self.clients:
                    self.buckets[i,self.phase[u],j%7].add(u)
        self.until = {}
        self.confirmed = {}
        self.sent = set()
        self.durable = set()
        self.paged = set()
        self.opener = set()
        self.dialogue = None
        self.times = defaultdict(list)
        self.meter = Counter()
        return self

    def venue_offer(self,p):
        # A remote reply originates outside the venue. Include both directions.
        return p in self.dialogue if self.dialogue is not None else super().venue_offer(p)

    def ready(self,u):
        return u in self.always or u in self.confirmed

    def pages(self):
        # Only payloads queued before the signed map may trigger this beat's
        # appointment. Active recipients can use a later same-beat arrival.
        self.paged = set()
        if self.timer==-1:
            return
        start = self.tick*b.BEAT
        phase = self.tick%3
        for i,queue in enumerate(self.dl):
            due = {}
            for due_at,_,pri,d in queue:
                if due_at<=start<d.post.expires and d.post.topic in PRIVATE:
                    u = target(d)
                    if not self.ready(u) and self.phase[u]==phase:
                        due[u] = min(due.get(u,(9,0)),(pri,d.post.born))
            for pri,due_at,_,d in self.scheduled[i]:
                if due_at<=start<d.post.expires and d.post.topic in PRIVATE:
                    u = target(d)
                    if not self.ready(u) and self.phase[u]==phase:
                        due[u] = min(due.get(u,(9,0)),(pri,d.post.born))
            if not due:
                continue
            self.stats['page_beats'] += 1
            if len(due)==1 or self.mode=='single':
                self.paged.add(min(due,key=due.get))
                self.stats['unselected'] += len(due)-1
            else:
                # One authenticated byte. High bit 0 names one of 128 seats.
                # High bit 1 uses a seven-cohort mask, with zero for idle.
                self.stats['mask_beats'] += 1
                for bucket in {self.bucket[u] for u in due}:
                    self.paged.update(self.buckets[i,phase,bucket])
                self.stats['addressed'] += len(due)
        assert self.paged<=self.poll[phase]

    def prepare(self,beat):
        super().prepare(beat)
        t = self.tick
        self.until = {u:end for u,end in self.until.items() if end>=t}
        self.confirmed = {u:end for u,end in self.confirmed.items() if end>=t}
        assert self.confirmed.keys()<=self.until.keys()
        self.pages()
        # Snapshot before this beat's offers. No use of a missed grant when
        # a post happens to arrive after it. Local work wakes on the next beat.
        self.listen = self.always.union(self.until,self.paged)
        self.check = self.listen.union(self.poll[t%3],self.sent)
        self.sent.clear()
        for pending in self.pending:
            self.check.update(u for u in pending if self.source[u] or self.request[self.home[u]].get(u))
        self.check.update(u for u in self.primary if self.records[u])
        if beat in b.ROWS and t>=self.first+9:
            row = b.ROWS[(beat-9)%18]
            for i,owner in self.zero.items():
                if owner in self.reserve:
                    role = self.cells[i]['role']
                    u = self.users[i][row*b.PRIMARY[role]]
                    if self.records[u]:
                        self.check.add(u)
        m = self.meter
        m['active'] += len(self.until.keys() & self.clients) if self.timer!=-1 else len(self.clients)
        m['page_wakes'] += len(self.paged-self.until.keys())
        for r,users in self.by_role.items():
            check = len(users & self.check)
            listening = len(users & self.listen)
            m['checks'] += check
            m['rx'] += check*(b.q.QK[beat]+self.frame['grant_budget_us'][r])
            down = (6-int(beat in (0,9))) if r=='SR' else 3
            m['data'] += listening*down
            m['rx'] += listening*down*b.q.rf(self.frame['down_sf'][r],108 if r=='SR' else 64)
            if not beat:
                m['rx'] += len(users & self.durable)*b.q.rf(b.PHY[r].control,idle.page_bytes(r))
        if not beat:
            self.durable.clear()

    def reciprocal(self,u,peer,received):
        reverse = self.directions.get((u,peer,not received),-100)
        self.directions[u,peer,received] = self.tick
        return reverse>=self.tick-self.long_hold

    def activate(self,u,peer,received=False,known=False):
        if u in self.always:
            return
        hold = self.hold
        if self.long_hold:
            # Only actual local activity can trigger the longer timer. The
            # sender includes a long/short flag in the protected link header.
            if self.reciprocal(u,peer,received) or (self.timer==-5 and self.radio.estimate[u]<10):
                hold = self.long_hold
        end = self.tick+hold
        self.until[u] = max(end,self.until.get(u,-1))
        if known:
            self.confirmed[u] = max(end,self.confirmed.get(u,-1))

    def arrive(self,p):
        if p.topic in PRIVATE:
            u = next(iter(p.targets.values()))[0]
            self.activate(p.sender,u)
            if u in self.clients:
                self.meter['sleep_offers'] += 1
            if p.serial in self.opener:
                self.meter['openers'] += 1
        super().arrive(p)

    def hears(self,u):
        return u in self.check and super().hears(u)

    def receives(self,u):
        return u in self.listen and super().receives(u)

    def down_ready(self,d,now):
        if d.post.topic not in PRIVATE:
            return True
        u = target(d)
        ok = self.ready(u) or u in self.paged
        if not ok:
            self.stats['held_for_page'] += 1
        return ok

    def upload(self,u,*args,**kwargs):
        before = self.stats['client_us']
        old = len(self.records[u])
        super().upload(u,*args,**kwargs)
        if self.stats['client_us']!=before:
            self.sent.add(u)
            if old and kwargs.get('primary'):
                self.durable.add(u)

    def leased_batch(self,u,*args):
        self.sent.add(u)
        super().leased_batch(u,*args)

    def accept_posts(self,u,posts,leased,now,width):
        if any(p.topic in PRIVATE for p in posts):
            # Timer starts next beat. Only decoded private uploads prove
            # readiness to the tower. There is no promotion-only uplink.
            for p in posts:
                if p.topic in PRIVATE:
                    self.activate(u,next(iter(p.targets.values()))[0],known=True)
            if self.timer!=-1 and u not in self.listen:
                self.listen.add(u)
                r = self.cells[self.home[u]]['role']
                n = (6-int(self.tick%18 in (0,9))) if r=='SR' else 3
                self.meter['data'] += n
                self.meter['rx'] += n*b.q.rf(self.frame['down_sf'][r],108 if r=='SR' else 64)
        super().accept_posts(u,posts,leased,now,width)

    def receive_down(self,d,pri,t,*args):
        p = d.post
        if p.topic not in PRIVATE:
            return super().receive_down(d,pri,t,*args)
        u = target(d)
        assert u in self.listen
        if not d.copies and not self.ready(u):
            d.cold = True
            self.stats['cold'] += 1
        first = not p.heard
        super().receive_down(d,pri,t,*args)
        if first and p.heard:
            self.activate(u,p.sender,received=True)
            if u in self.clients:
                self.times['sleep'].append(t-p.born)
            if self.venue_offer(p):
                self.times['opener' if p.serial in self.opener else 'follow'].append(t-p.born)

    def extra_copy(self,d):
        if d.cold:
            # Three blind attempts. No success oracle, even after a reply.
            if d.copies<3:
                gap = 3 if d.copies==1 else 6
                self.enqueue_dl(d,(self.tick+gap)*b.BEAT,1)
                self.stats['cold_repeats'] += 1
                return True
            return False
        return super().extra_copy(d)


def run(workload,timer,seed,burst,mode='mask'):
    base = 'dense' if workload in ('pairs','remote','pauses') else workload
    sim = conv.scenario(base,'double',seed,simulation=Standby).start(timer,burst,mode)
    if workload in ('pairs','remote','pauses'):
        exchanges(sim,workload=='remote',workload=='pauses')
    r = conv.measure(sim)
    r.update(policy='focused',burst=burst,period=6,heartbeat=6,costs=dict(sim.grant_cost),
             waits=dict(sim.waits),weak_count=len(sim.weak),timer=timer,mode=mode,
             workload=workload,meter=dict(sim.meter),times=dict(sim.times),clients=len(sim.clients))
    r['frame'] = max((f for _,f in sim.shapes),key=lambda f:f['close_us'])
    for key in ('weak_private','local','routed','regional'):
        lat = sim.weak_private if key=='weak_private' else sim.lat[key]
        r['counts'][key+'_in10'] = sum(x<=b.BEAT for x in lat)
    return r


def combine(records):
    first = records[0]
    w = first['workload']
    result = s.combine(w,records)
    hours = result['hours']
    clients = sum(r['clients']*r['settings'][0]['hours'] for r in records)
    c = sum((Counter(r['meter']) for r in records),Counter())
    timer = first['timer']
    label = ('always' if timer==-1 else '90/180 margin' if timer==-5 else
             '/'.join(str(n*10) for n in ADAPTIVE[timer])
             if timer in ADAPTIVE else str(timer))
    out = dict(workload=w,timer_s=timer,hold_seconds=label,selector=first['mode'],burst=first['burst'],
               hours=hours,client_hours=clients,active_pct=b.pct(c['active'],clients*360),
               checks_h=round(c['checks']/clients,3),data_windows_h=round(c['data']/clients,3),
               rx_s_h=round(c['rx']/clients/b.SECOND,3),page_wakes_h=round(c['page_wakes']/clients,3))
    for key,n in [('sleep',c['sleep_offers']),('opener',c['openers']),('follow',result['venue_wanted']-c['openers'])]:
        if key=='follow' and not c['openers']:
            n = 0
        v = [x for r in records for x in r['times'].get(key,())] if n else []
        assert len(v)<=n
        for k,value in b.metric(v,n).items():
            out[key+'_'+k] = value
    for key in ('page_beats','mask_beats','unselected','cold','cold_repeats','held_for_page'):
        out[key] = sum(r['counts'].get(key,0) for r in records)
    out.update(result)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('workload',choices=WORKLOADS)
    p.add_argument('--timers',type=int,nargs='+',default=[SELECTED_TIMER],
                   help='seconds, -1 always, -2 reciprocal 40/120 s, -3 60/180 s, -4 90/180 s, '
                        '-5 also extend below 10 dB estimated margin')
    p.add_argument('--seeds',type=int,nargs='+',default=s.ctl.SEEDS)
    p.add_argument('--burst',type=int,choices=range(19),default=6)
    p.add_argument('--selector',choices=('mask','single'),default='mask')
    paths = p.add_mutually_exclusive_group()
    paths.add_argument('--save',type=Path)
    paths.add_argument('--read',type=Path)
    a = p.parse_args()
    if len(set(a.seeds))!=len(a.seeds):
        p.error('use distinct seeds')
    if a.save:
        a.save.mkdir(parents=True,exist_ok=True)
    def rows():
        for timer in a.timers:
            runs = []
            for seed in a.seeds:
                name = f'{a.workload}_{a.selector}_{timer}_{a.burst}_{seed}.json'
                if a.read:
                    r = json.loads((a.read/name).read_text())
                    if (r['workload'],r['mode'],r['timer'],r['burst'],r['settings'][0]['seed'])!=(
                            a.workload,a.selector,timer,a.burst,seed):
                        p.error('mismatched trial '+name)
                else:
                    r = run(a.workload,timer,seed,a.burst,a.selector)
                    if a.save:
                        with (a.save/name).open('x') as f:
                            json.dump(r,f,separators=(',',':'))
                runs.append(r)
            yield combine(runs)
    idle.write(rows())


if __name__=='__main__':
    main()
