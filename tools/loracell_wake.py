#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation tables CC BY 4.0.
"""Target wake time on the mixed five-second network. No battery model."""
import argparse
from collections import Counter
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

from loracell_dedicated import GRAPHS, SEEDS, Swift, policy, w


def budgets(events):
    """Pay for the entire reserved downlink window, including its guard."""
    cost = Counter()
    fallback = Counter()
    for kind,role,at,n,width in events:
        if kind=='F':
            # The first fallback window is uplink. Only the second
            # appointment can carry a protected downlink.
            fallback[role] += n
            if fallback[role]==2:
                cost[role] += width
        elif kind=='D':
            cost[role] += n*width
        elif kind=='R' and role[0]=='local-d':
            cost[role[1]] += n*width
        elif kind=='R' and role[0]=='town' and role[1]=='R' and role[2][0]=='local-d':
            cost['town'] += n*width
    return cost


class Wake(w.Service):
    def install(self):
        super().install()
        self.cohorts = {'standby':self.enrolled-self.always, 'continuous':self.enrolled & self.always}
        assert sum(map(len,self.cohorts.values()))==len(self.enrolled)==416
        self.watch = {k:Counter() for k in self.cohorts}
        self.by_user = {}
        for name,users in self.cohorts.items():
            for u in users:
                self.by_user[u] = self.watch[name]
        if self.every:
            self.timer = -1
            self.always = self.enrolled.copy()
        self.observed_tx = 0

    def record(self,u,lane,before,collision):
        super().record(u,lane,before,collision)
        us = self.stats['client_us']-before
        self.observed_tx += us
        if us and w.START<=self.tick*w.B<w.END:
            self.by_user[u]['tx_us'] += us
            self.by_user[u]['tx'] += 1

    def prepare(self,beat):
        super().prepare(beat)
        if not w.START<=self.tick*w.B<w.END:
            return
        costs = budgets(self.events)
        for i,seats in enumerate(self.users):
            role = self.cells[i]['role']
            control = w.t.b.q.QK[beat]+self.frame['grant_budget_us'][role]
            down = costs['town' if i in self.hot else role]
            assert down>0 and 0<control<control+down<w.B
            for name,users in self.cohorts.items():
                group = users.intersection(seats)
                c = self.watch[name]
                checks = len(group & self.check)
                listen = len(group & self.listen)
                assert listen<=checks
                c['beats'] += len(group)
                c['checks'] += checks
                c['listens'] += listen
                c['pages'] += len((group & self.paged)-self.until.keys())
                c['control_us'] += checks*control
                c['down_us'] += listen*down
                c['continuous_us'] += len(group)*(control+down)


def trial(job):
    load,graph,seed,every = job
    records = []
    original = w.metrics

    def observe(m):
        result = original(m)
        c = result['counts']
        assert m.observed_tx==c['client_us']
        for name,counts in m.watch.items():
            n = len(m.cohorts[name])
            assert counts['beats']==n*720
            assert counts['beats']//3<=counts['checks']<=counts['beats']
            if every or name=='continuous':
                assert counts['listens']==counts['checks']==counts['beats']
            records.append(dict(load=load,graph=graph,seed=seed,mode='always' if every else 'adaptive',
                                cohort=name,clients=n,hours=2,
                                **{k:counts[k] for k in ('checks','listens','pages','control_us',
                                                        'down_us','continuous_us','tx','tx_us')},
                                **{k:c[k] for k in ('all_planned','all_verified','dm10','proof60',
                                                   'samples','landed','regional_wanted','regional_heard')}))
        return result

    with patch.object(w,'Service',Wake),patch.object(Wake,'every',every,create=True), \
            patch.object(w,'metrics',observe),patch.dict(w.LOAD,{load:load}), \
            patch.object(w.shared,'GroupCustody',Swift),policy('idle'):
        w.trial((load,'5',graph,seed))
    return records


def main():
    import csv
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--seeds',nargs='+',type=int,default=SEEDS)
    parser.add_argument('--loads',nargs='+',choices=w.dl.LEVELS,default=['event'])
    parser.add_argument('--workers',type=int,default=4)
    a = parser.parse_args()
    if not __debug__ or a.workers<1 or any(len(set(x))!=len(x) for x in (a.seeds,a.loads)):
        parser.error('Require assertions, unique inputs and positive workers')
    a.output.mkdir(parents=True)
    jobs = product(a.loads,GRAPHS,a.seeds,(False,True))
    with Pool(a.workers) as pool, (a.output/'trials.csv').open('x',newline='') as f:
        for j,rows in enumerate(pool.imap(trial,jobs)):
            if not j:
                writer = csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
                writer.writeheader()
            if j%2==0:
                baseline = rows
            else:
                for a,b in zip(baseline,rows,strict=True):
                    for k in ('seed','clients','graph','cohort','all_planned','samples','regional_wanted'):
                        assert a[k]==b[k]
            writer.writerows(rows)
            f.flush()
            print(j+1,rows[0]['mode'],rows[0]['graph'],rows[0]['seed'],flush=True)


if __name__=='__main__':
    main()
