#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Stationary per-role private load on the 90/180 s mixed QK service."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import random

import qk_coverage as rf
import qk_standby as sb
from qk_standby import b, conv

HOUR = 3600*b.SECOND
START,END = 18*HOUR,20*HOUR
LOCAL = dict(SR=.9,MR=.5,LR=.1)
ROLES = ('SR','MR','LR')


def flows(sim,rates,local,rng):
    """One unit is six local messages or three in each direction across sites."""
    ends = []
    for i,cell in enumerate(sim.cells):
        role = cell['role']
        count = round(4*rates[role]/6)
        nearby = round(count*(1 if local else LOCAL[role]))
        for _ in range(nearby):
            yield i,i
        ends.extend([i]*(2*(count-nearby)))
    if not ends:
        return
    # Pair the balanced remote demand without self-routes. With at least six
    # sites of every active role, no site owns more than a sixth of the ends.
    rng.shuffle(ends)
    for k in range(0,len(ends),2):
        if ends[k]==ends[k+1]:
            i = ends[k]
            while True:
                j = rng.randrange(len(ends))
                if ends[j]!=i and ends[j^1]!=i:
                    ends[j],ends[k+1] = i,ends[j]
                    break
    for k in range(0,len(ends),2):
        assert ends[k]!=ends[k+1]
        yield ends[k],ends[k+1]


def demand(sim,rates,pattern,participants=None):
    if participants is None:
        participants = sim.users
    rng = random.Random(sim.a.seed+7915)
    for tick,batch in sim.traffic.items():
        sim.traffic[tick] = [p for p in batch if p.topic not in sb.PRIVATE]
    def users(i,j):
        if i==j:
            return rng.sample(participants[i],2)
        return rng.choice(participants[i]),rng.choice(participants[j])
    for i,j in flows(sim,rates,pattern=='local',random.Random(sim.a.seed+7914)):
        src,dst = users(i,j)
        t = rng.randrange(4*HOUR)
        for k in range(6):
            if pattern=='scatter':
                src,dst = users(i,j) if k%2==0 else users(j,i)
                t = rng.randrange(4*HOUR)
            elif k:
                t += rng.choice((5,10,15,20,30,45,60,90))*b.SECOND
            born = 17*HOUR+t%(4*HOUR)
            post = b.Post(born,src,'local' if i==j else 'routed',
                          {sim.home[dst]:(dst,)},0,born+HOUR)
            sim.traffic[born//b.BEAT].append(post)
            src,dst = dst,src
    for serial,p in enumerate(sorted((p for group in sim.traffic.values() for p in group),
                                     key=lambda p:p.born),1):
        p.serial = serial


class Load(sb.Standby):
    def load(self,rates,pattern,burst,participants=None):
        self.start(sb.SELECTED_TIMER,burst,'mask')
        demand(self,rates,pattern,participants)
        self.done = {}
        self.census = [Counter() for _ in self.cells]
        self.forwarded = [set() for _ in self.cells]
        return self

    def receive_down(self,d,pri,t,*args):
        p = d.post
        before = len(p.heard)
        super().receive_down(d,pri,t,*args)
        if p.topic in sb.PRIVATE and not before and p.heard:
            self.done[p.serial] = t
        if START<=t<END:
            c = self.census[d.site]
            c['private_copies' if p.topic in sb.PRIVATE else 'group_copies'] += 1
            if p.topic not in sb.PRIVATE:
                c['group_receives'] += len(p.heard)-before

    def parcel(self,edge,start,cutoff):
        parcel = super().parcel(edge,start,cutoff)
        if parcel and START<=start<END:
            i = edge[0]
            for _,_,chat,_,body in parcel.items:
                if chat and body[0].topic in sb.PRIVATE:
                    p = body[0]
                    self.census[i]['radio_private'] += 1
                    if self.home[p.sender]!=i:
                        self.forwarded[i].add(p.serial)
        return parcel

    def collected(self,reading,site,now):
        if site in self.bridge.hubs and START<=now<END:
            self.census[self.home[reading[0]]]['readings'] += 1
        return super().collected(reading,site,now)

    def tx(self,site,us,key):
        before = self.air[site]
        super().tx(site,us,key)
        if START<=self.tick*b.BEAT<END:
            # Control.tx replaces the nominal full grant by its actual price.
            self.census[site]['air_us'] += self.air[site]-before
            self.census[site][key+'_tx'] += 1

    def arrive(self,p):
        if START<=p.born<END and p.topic in sb.PRIVATE and len(self.source[p.sender])>=16:
            self.census[self.home[p.sender]]['overflow'] += 1
        super().arrive(p)

    def result(self):
        latency = defaultdict(list)
        # Derive the offer cohort afresh so repeated comparisons are idempotent.
        census = [c.copy() for c in self.census]
        for p in self.posts:
            if p.topic not in sb.PRIVATE:
                continue
            i = self.home[p.sender]
            j = next(iter(p.targets))
            c = census[i]
            t = self.done.get(p.serial)
            if t and START<=t<END:
                c['served'] += 1
                c['local' if i==j else 'outgoing'] += 1
                census[j]['received'] += 1
                census[j]['incoming'] += i!=j
            if not START<=p.born<END:
                continue
            weak = self.radio.tier[p.targets[j][0]]=='weak'
            c['offers'] += 1
            c['nearby'] += i==j
            c['weak'] += weak
            c['no_upload'] += j not in p.arrived
            if t and t<p.expires:
                delta = t-p.born
                latency[self.cells[i]['role']].append(delta)
                c['delivered'] += 1
                c['weak_delivered'] += weak
                c['local_delivered'] += i==j
                for sec in (10,60,120,300):
                    c['by'+str(sec)] += delta<=sec*b.SECOND
        stats = {}
        for role,sites in self.sites.items():
            for i in sites:
                census[i]['transit'] = len(self.forwarded[i])
                assert census[i]['air_us']<=2*self.site_peak[i]
            c = sum((census[i] for i in sites),Counter())
            assert c['served']==c['outgoing']+c['local']
            assert c['received']==c['incoming']+c['local']
            assert c['delivered']==len(latency[role])
            stats[role] = dict(counts=dict(c),latency=latency[role],sites=len(sites),
                               peak=max(self.site_peak[i] for i in sites)/b.SECOND)
        assert sum(x['served'] for x in census)==sum(x['received'] for x in census)
        return stats


def run(seed,rates,pattern,burst):
    sim = conv.scenario('dense','double',seed,simulation=Load).load(rates,pattern,burst)
    sim.run().summary()
    assert len(sim.done)==len(sim.lat['local'])+len(sim.lat['routed'])
    counts = {k:sim.stats[k] for k in ('regional_wanted','samples','sensor_core','relay_chat_drop',
                                        'relay_reading_drop','pending_ack','pending_data','retries')}
    counts['regional'] = len(sim.lat['regional'])
    return dict(seed=seed,rates=rates,pattern=pattern,burst=burst,stats=sim.result(),network=counts,
                license=sb.idle.LICENSE)


def combine(runs):
    first = runs[0]
    net = sum((Counter(r['network']) for r in runs),Counter())
    for role in ROLES:
        group = [r['stats'][role] for r in runs]
        hours = 2*sum(g['sites'] for g in group)
        c = sum((Counter(g['counts']) for g in group),Counter())
        m = b.metric([x for g in group for x in g['latency']],c['offers'])
        row = dict(pattern=first['pattern'],burst=first['burst'],region='-'.join(
                   str(first['rates'][r]) for r in ROLES),role=role,radius_m=rf.RADIUS[role],
                   seats=b.PHY[role].seats,target_h=first['rates'][role],site_hours=hours,
                   seeds=' '.join(str(r['seed']) for r in runs))
        for k in ('offers','served','received','local','outgoing','incoming','transit','radio_private',
                  'readings','private_copies','group_copies','group_receives','down_tx','relay_tx'):
            row[k+'_h'] = round(c[k]/hours,3)
        row.update(touched_h=round((c['served']+c['incoming'])/hours,3),offers=c['offers'],
                   delivered=c['delivered'],delivery_pct=m['pct'],p50_s=m['p50'],p95_s=m['p95'],
                   local_pct=b.pct(c['nearby'],c['offers']),weak_pct=b.pct(c['weak_delivered'],c['weak']),
                   no_destination_cell=c['no_upload'],overflow=c['overflow'])
        for sec in (10,60,120,300):
            k = 'by'+str(sec)
            row[k+'_pct'] = b.pct(c[k],c['offers'])
            row[k+'_h'] = round(c[k]/hours,3)
        row.update(tx_s_h=round(c['air_us']/hours/b.SECOND,3),peak_s=round(max(g['peak'] for g in group),3),
                   network_sensor_pct=b.pct(net['sensor_core'],net['samples']),
                   network_regional_pct=b.pct(net['regional'],net['regional_wanted']),
                   network_relay_chat_drop=net['relay_chat_drop'],network_relay_reading_drop=net['relay_reading_drop'],
                   license=sb.idle.LICENSE)
        yield row


def vector(text):
    rates = tuple(int(n) for n in text.split(','))
    if len(rates)!=3 or any(not 0<=n<=5000 for n in rates):
        raise argparse.ArgumentTypeError('expected SR,MR,LR integer rates between 0 and 5000')
    return dict(zip(ROLES,rates))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rates',nargs='+',type=vector,required=True,help='SR,MR,LR per site-hour')
    p.add_argument('--pattern',choices=('mixed','local','scatter'),default='mixed')
    p.add_argument('--seeds',type=int,nargs='+',default=sb.s.ctl.SEEDS)
    p.add_argument('--burst',type=int,choices=range(19),default=6)
    paths = p.add_mutually_exclusive_group()
    paths.add_argument('--save',type=Path)
    paths.add_argument('--read',type=Path)
    a = p.parse_args()
    if len(set(a.seeds))!=len(a.seeds):
        p.error('use distinct seeds')
    if a.save:
        a.save.mkdir(parents=True,exist_ok=True)
    def rows():
        for rates in a.rates:
            runs = []
            for seed in a.seeds:
                name = '_'.join(map(str,[a.pattern,a.burst,*rates.values(),seed]))+'.json'
                if a.read:
                    r = json.loads((a.read/name).read_text())
                    if (r['pattern'],r['burst'],r['rates'],r['seed'])!=(a.pattern,a.burst,rates,seed):
                        p.error('mismatched run '+name)
                else:
                    r = run(seed,rates,a.pattern,a.burst)
                    if a.save:
                        with (a.save/name).open('x') as f:
                            json.dump(r,f,separators=(',',':'))
                runs.append(r)
            yield from combine(runs)
    sb.idle.write(rows())


if __name__=='__main__':
    main()
