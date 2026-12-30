#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Admission versus message pressure in the mixed QK tower model."""
import argparse
from collections import Counter
import json
from math import ceil
from pathlib import Path
import random
import qk_cell_load as load
from qk_cell_load import START,END,ROLES,b,conv,sb

# Number of eighths of the role-specific seat limit. Fixed primary geometry.
LEVELS = (4,6,7,8)
CASES = ('scaled','fixed','plus25','plus50','talkers','spread','paced','six','quiet')
BASE = dict(SR=1152,MR=96,LR=36)


def count(role,level):
    return b.PHY[role].seats*level//8


def traffic(case,level):
    if case=='six':
        return {r:6*count(r,level) for r in ROLES}
    if case=='paced':
        return dict(SR=1152,MR=72,LR=24)
    scale = dict(scaled=level/6,fixed=1,plus25=1.25,plus50=1.5,talkers=1,spread=1,quiet=0)[case]
    return {r:round(v*scale) for r,v in BASE.items()}


def senders(role,level,case):
    if case=='quiet':
        return 0
    if case in ('talkers','paced','spread'):
        return min(count(role,level),BASE[role]//(6 if case=='spread' else 12))
    return count(role,level)


def capacity(role,window):
    # Nonoverlapping five-minute windows, with page/admission substitutions.
    t = START//b.BEAT+30*window
    return 90 if role!='SR' else 180-sum(k%9==0 for k in range(t,t+30))


def admission_holds(windows):
    """Replay a downlink-only warning at each five-minute boundary of one site."""
    hold = False
    high = low = 0
    for used,total in windows:
        high = high+1 if 4*used>=3*total else 0
        low = low+1 if 5*used<3*total else 0
        if high>=2 or 10*used>=9*total:
            hold = True
        elif low>=2:
            hold = False
        yield hold


class Occupancy(load.Load):
    def admit(self,level,case,burst):
        rng = random.Random(self.a.seed+36108)
        self.enrolled = set()
        self.talkers = []
        for i,seats in enumerate(self.users):
            role = self.cells[i]['role']
            # Nested random subsets of the same balanced RF placement.
            order = rng.sample(seats,len(seats))
            active = order[:count(role,level)]
            self.enrolled.update(active)
            chosen = set(active[:senders(role,level,case)])
            # Preserve the full run's deterministic sender indexing.
            self.talkers.append([u for u in seats if u in chosen])
        self.reserve = self.reserve & self.enrolled
        for group in list(self.net.members.values())+list(self.net.events):
            for site,members in group.items():
                group[site] = [u for u in members if u in self.enrolled]
        # Keep the same multicast timeline. Replace a missing publisher by
        # an enrolled subscriber, preferring the original serving site.
        g = random.Random(self.a.seed+36109)
        for batch in self.traffic.values():
            for p in batch:
                if p.topic in sb.PRIVATE:
                    continue
                p.targets = {i:tuple(u for u in members if u in self.enrolled)
                             for i,members in p.targets.items() if self.enrolled.intersection(members)}
                if p.sender>=0 and p.sender not in self.enrolled:
                    pool = p.targets.get(self.home[p.sender]) or tuple(u for a in p.targets.values() for u in a)
                    p.sender = g.choice(pool)
                assert p.targets and (p.sender<0 or p.sender in p.targets[self.home[p.sender]])
        self.load(traffic(case,level),'mixed',burst,self.talkers)
        self.clients.intersection_update(self.enrolled)
        for group in list(self.by_role.values())+self.poll+list(self.buckets.values()):
            group.intersection_update(self.enrolled)
        assert self.clients|self.live==self.enrolled
        self.filled = Counter()
        return self

    def tx(self,site,us,key):
        super().tx(site,us,key)
        if key=='down' and START<=self.tick*b.BEAT<END:
            self.filled[site,(self.tick*b.BEAT-START)//(30*b.BEAT)] += 1

    def result(self):
        stats = super().result()
        for role,sites in self.sites.items():
            samples = [(self.filled[i,n],capacity(role,n)) for i in sites for n in range(24)]
            assert all(0<=num<=den for num,den in samples)
            assert sum(n for n,_ in samples)==stats[role]['counts'].get('down_tx',0)
            stats[role]['windows'] = samples
        return stats


def run(seed,level,case,burst=6):
    sim = conv.scenario('dense','double',seed,simulation=Occupancy)
    sim.admit(level,case,burst).run().summary()
    assert sim.stats['samples']==len(sim.enrolled)*80
    assert all(not sim.records[u] for u in range(sim.n) if u not in sim.enrolled)
    keys = ('regional_wanted','samples','sensor_core','relay_chat_drop','relay_reading_drop',
            'pending_ack','pending_data','retries')
    net = {k:sim.stats[k] for k in keys}
    net['regional'] = len(sim.lat['regional'])
    return dict(seed=seed,rates=traffic(case,level),pattern=case,burst=burst,level=level,
                stats=sim.result(),network=net,license=sb.idle.LICENSE)


def combine(runs):
    level = runs[0]['level']
    case = runs[0]['pattern']
    for result in load.combine(runs):
        role = result['role']
        windows = [pair for r in runs for pair in r['stats'][role]['windows']]
        ratios = sorted(n/d for n,d in windows)
        result['enrolled'] = count(role,level)
        result['seats_free'] = result['seats']-result['enrolled']
        result['participants'] = senders(role,level,case)
        result['seat_pct'] = 100*level/8
        result['dl_use_pct'] = b.pct(sum(n for n,_ in windows),sum(d for _,d in windows))
        result['dl_p95_pct'] = round(100*ratios[ceil(.95*len(ratios))-1],3)
        result['windows_90_pct'] = b.pct(sum(r>=.9 for r in ratios),len(ratios))
        # Each site contributes 24 consecutive samples. Reset between sites.
        held = sum(sum(admission_holds(windows[i:i+24])) for i in range(0,len(windows),24))
        result['hold_pct'] = b.pct(held,len(windows))
        yield result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cases',nargs='+',choices=CASES,default=['scaled'])
    p.add_argument('--eighths',nargs='+',type=int,choices=LEVELS,default=LEVELS)
    p.add_argument('--seeds',nargs='+',type=int,default=sb.s.ctl.SEEDS)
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
        for case in a.cases:
            for level in a.eighths:
                runs = []
                for seed in a.seeds:
                    name = f'{case}_{level}_{a.burst}_{seed}.json'
                    if a.read:
                        r = json.loads((a.read/name).read_text())
                        if (r['pattern'],r['level'],r['burst'],r['seed'])!=(case,level,a.burst,seed):
                            p.error('mismatched trial '+name)
                    else:
                        r = run(seed,level,case,a.burst)
                        if a.save:
                            with (a.save/name).open('x') as f:
                                json.dump(r,f,separators=(',',':'))
                    runs.append(r)
                yield from combine(runs)
    sb.idle.write(rows())


if __name__=='__main__':
    main()
