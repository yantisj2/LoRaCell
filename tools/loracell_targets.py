#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Keep prompt arrival distinct from eventual sender proof and multicast reach."""
import argparse
import csv
from collections import Counter
from dataclasses import replace
from itertools import product
from fractions import Fraction
from multiprocessing import Pool
from pathlib import Path
import random
from unittest.mock import patch

from loracell_dedicated import Dedicated, GRAPHS, SEEDS, Swift, policy, save, w

LEVELS = ('eighth','quarter','half','three_quarters','event','ten')
POSTS = ('30','60','120','240','480','960','1920')
EXTRA = {'three_quarters':(108,900,9),'three_eighths':(54,450,Fraction(9,2)),
         'five_eighths':(90,750,Fraction(15,2))}
POLICIES = {
    'default':w.RECOVERY,
    'late':replace(w.RECOVERY,replay=True,probe=(18,45,90,150,240),
                   reopen=(12,36,90,180,240,300)),
    # Reuse the original inquiry and replay handling, 32 sender IDs and
    # 192 repair records. All probes and reopened attempts take actual slots.
    'repair':replace(w.RECOVERY,replay=True,probe=(6,18,45,90,180,270),
                     reopen=(6,18,45,90,180,270)),
}


def meets(done,total,permille):
    if not 0 <= done <= total:
        raise ValueError('inconsistent counts')
    return int(done*1000 >= permille*total) if total else ''


class Isolated(Dedicated):
    roster = 416
    batch = 0
    destination = 'default'

    def install(self):
        super().install()
        if not self.post_rate:
            return
        self.groups.clear()
        self.replies.clear()
        self.traffic.clear()
        members = self.net.members['regional']
        assert sum(map(len,members.values())) == 104
        rnd = random.Random(self.a.seed+6301)
        for j in range(4*self.post_rate):
            at = 17*w.H+rnd.randrange(4*w.H)
            sender = rnd.choice(members[rnd.choice(list(members))])
            post = w.t.b.Post(at,sender,'regional',dict(members),j+1,at+w.H)
            self.traffic[at//w.B].append(post)
            self.group_offer.append(post)


def trial(job):
    service,option,level,graph,seed = job
    cls = w.Service if service=='mixed' else Isolated
    rate = int(level) if service=='group' else 0
    load = 'eighth' if rate else level
    with patch.dict(w.dl.LEVELS,EXTRA),patch.dict(w.LOAD,{load:load}), \
            patch.object(w,'Service',cls),patch.object(cls,'post_rate',rate,create=True), \
            patch.object(cls,'recovery_config',POLICIES[option]), \
            patch.object(w.shared,'GroupCustody',Swift),policy('idle'):
        row = w.trial((load,'5',graph,seed))
    c = Counter(row['counts'])
    assert row['hours']==2 and row['boards']==28 and c['clients']==416
    assert 0<=c['proof60']<=c['all_verified']<=c['all_delivered']<=c['all_planned']
    assert c['regional60']<=c['regional_heard']<=c['regional_wanted']
    assert c['regional_wanted']%103==0
    assert (service=='group')==(c['all_planned']==0)
    assert (service=='dm')==(c['regional_wanted']==0)
    assert c['samples']==(16640 if service=='mixed' else 0)
    assert c['alarm_n']==c['urgent_n']==(384 if service=='mixed' else 0)
    return dict(service=service,policy=option,level=level,graph=graph,seed=seed,hours=2,
                trace=row['trace'],group_trace=row['groups_trace'],
                **{k:c[k] for k in ('all_planned','dm10','proof60','all_delivered','all_verified',
                                    'regional_wanted','regional60','regional_heard','alarm_n','alarm180',
                                    'urgent_n','urgent_verified','samples','fresh','landed',
                                    'tower_us','client_us','peak_us')},
                dm_pass=meets(c['all_verified'],c['all_planned'],999),
                group_pass=meets(c['regional_heard'],c['regional_wanted'],990))


def report(rows):
    """Pool counts for display, but apply the pass criteria before pooling."""
    from collections import defaultdict
    groups = defaultdict(Counter)
    paired = {}
    for r in rows:
        key = (r['service'],r['level'],r['graph'],r['seed'])
        demand = tuple(r[x] for x in ('trace','group_trace','all_planned','regional_wanted','samples'))
        assert paired.setdefault(key,demand)==demand
        c = groups[r['service'],r['policy'],r['level']]
        c['runs'] += 1
        for k in ('dm10','proof60','all_planned','all_verified','dm_pass','group_pass',
                  'regional60','regional_heard','regional_wanted','hours'):
            c[k] += int(r[k] or 0)
    for key,c in groups.items():
        def ratio(k,total):
            return f"{100*c[k]/c[total]:.4f}%"
        print(*key, end=' ')
        if c['all_planned']:
            print(f"{c['all_planned']/c['hours']:.2f} DM/h",
                  '10s',ratio('dm10','all_planned'),'receipt60',ratio('proof60','all_planned'),
                  'final',ratio('all_verified','all_planned'),f"{c['dm_pass']}/{c['runs']} passed",end=' ')
        if c['regional_wanted']:
            print(f"{c['regional_wanted']/(103*c['hours']):.2f} group posts/h",
                  '60s',ratio('regional60','regional_wanted'),
                  'final',ratio('regional_heard','regional_wanted'),
                  f"{c['group_pass']}/{c['runs']} passed",end='')
        print()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    cli.add_argument('service',choices=('dm','group','mixed'))
    cli.add_argument('--policies',nargs='+',choices=POLICIES)
    cli.add_argument('--levels',nargs='+')
    cli.add_argument('--workers',type=int,default=4)
    cli.add_argument('--seeds',type=int,nargs='+',default=SEEDS)
    a=cli.parse_args()
    levels=POSTS if a.service=='group' else LEVELS+('three_eighths','five_eighths')
    selected=a.levels or (POSTS if a.service=='group' else LEVELS)
    opts=a.policies or (['default'] if a.service=='group' else ['default','repair'])
    if (not __debug__ or a.workers<1 or not set(selected)<=set(levels)
            or (a.service=='group' and opts!=['default'])
            or any(len(set(x))!=len(x) for x in (selected,opts,a.seeds))):
        cli.error('Require assertions, valid unique levels, policies, seeds and workers')
    a.output.mkdir(parents=True)
    jobs=product([a.service],opts,selected,GRAPHS,a.seeds)
    with Pool(a.workers) as pool:
        save(a.output/'trials.csv',pool.imap(trial,jobs))
    with (a.output/'trials.csv').open() as f:
        report(csv.DictReader(f))


if __name__=='__main__':
    main()
