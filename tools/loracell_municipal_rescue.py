#!/usr/bin/env python3
# Copyright (c) 2027 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Replay municipal priority outages with one timed SF10 receive choice per client."""
import argparse
import csv
from itertools import product
from multiprocessing import Pool
from pathlib import Path
import random
from unittest.mock import patch

import loracell_qos_peering as peer
import loracell_neighbor as nr
from loracell_fallback import centers
from loracell_engineering import SEEDS
from loracell_qos_peering import w, S, START, END

MIXES = ('balanced','sensors','chat')
# The timing screen uses a sequential noise stream. The final policies
# key partner-map noise by realization, experiment seed, frame and sender.
TIMERS = {'current':0, 'after2':2, 'after4':4, 'after6':6, 'after8':8, 'after10':10}
LIMITS = {'paired':None, 'guarded':0, 'deficit':-6, 'reclaim':-6}
INDEXED = ('quiet',*LIMITS)
SCENARIOS = TIMERS | dict.fromkeys(INDEXED,4)
FIELDS = ('all_planned dm10 all_delivered proof60 all_verified urgent_n urgent_verified '
          'regional_wanted regional60 regional_heard samples landed fresh peak_us q_peak '
          'slots tower_us client_us alarm_n alarm180').split()


def choose(misses,threshold,eligible):
    # One receiver. After N missed maps alternate peer/home until a decode.
    return bool(eligible and threshold and misses>=threshold and (misses-threshold)%2==0)


class PairedMap(w.Service):
    threshold = realization = 0
    mr_diversity = quiet = False
    mr_limit = None

    def configure_rescue(self,a):
        super().configure_rescue(a)
        self.missed = {}
        self.rescue_noise = random.Random(self.a.seed+903197)
        self.switched = set()
        self.mr_owners = set()
        return self

    def trunk(self,role,start,width):
        # Two ordinary repetitions at both MR sites. Preassign the third
        # to one marginal side. The other side commits to RX even if empty.
        if not self.mr_diversity or role!=('rescue','MR',2):
            return super().trunk(role,start,width)
        sites = self.sites['MR']
        assert self.reps==3 and not self.mr_owners
        for i in sites:
            j = self.partner[i]
            if self.mr_limit is not None:
                weak = any(self.radio.estimate[u]<self.mr_limit for u in self.authorized[i])
                if j in self.support or not weak:
                    continue
            if (i in self.support and j in sites and self.partner[j]==i
                    and (j not in self.support or self.side[i]==self.tick%2)):
                self.mr_owners.add(i)
        listen = {self.partner[i] for i in self.mr_owners}
        assert not (listen & self.mr_owners)
        self.sites['MR'] = [i for i in sites if i not in listen]
        self.diag['mr_rx'] += len(listen)
        try:
            super().trunk(role,start,width)
            # The non-owner is done after its second repetition too.
            for j in listen:
                for p in self.pending_pool.get(('MR',j),()):
                    self.diag['mr_skipped'] += 1
                    if p not in self.won:
                        self.failed_alerts.append(p)
        finally:
            self.sites['MR'] = sites
            self.mr_owners.clear()

    def listen_peer(self,p,i,start,width):
        if i not in self.mr_owners:
            return super().listen_peer(p,i,start,width)
        assert self.partner[i] not in self.sites['MR']
        # A stale timestamp is visible on the received report. No knowledge
        # of whether the original uplink ever reached its home receiver.
        if start-p.born>=20*S:
            nr.Diversity.listen_peer(self,p,i,start,width)

    def map_heard(self,p,site,role,second):
        # A preauthorized paired map grants one use of the existing home pool.
        u = p.sender
        previous,tick,n = self.missed.get(u,(None,None,0))
        if previous is not p or self.tick!=tick+1:
            n = 0
        other = self.partner[site]
        eligible = (self.threshold and not second and self.early and self.staggered and role=='SR'
                    and site>=8 and other>=8 and other in self.sites[role]
                    and other in self.support and self.partner[other]==site
                    and centers(site,self.tick)[4]!=centers(other,self.tick)[4])
        alternative = choose(n,self.threshold,eligible and (not self.quiet or not self.attempts[p]))
        # Advance the same control draws for paired comparisons. Never select
        # on the outcome, combine two decodes or transmit without permission.
        home = super().map_heard(p,site,role,second)
        if alternative:
            assert u in self.authorized[site] and self.cached[u]==site and u not in self.forced
            assert self.rescue_period==1 and self.variant_rx.mode=='stagger'
            self.diag['peer_checks'] += 1
            rng = (random.Random((self.realization<<72)+(self.a.seed<<40)+(self.tick<<20)+u)
                   if self.quiet else self.rescue_noise)
            power = self.power2[u]+self.peer_shadow(u)+rng.gauss(0,4)
            if rng.randrange(32)==0:
                power -= 12
            if (self.radio.attenuation and 18*360+90<=self.tick<18*360+150
                    and other in self.storm):
                power -= self.radio.attenuation
            ok = power>=nr.rf.q.THRESH[10] and rng.random()>=self.a.control_loss
            if ok:
                self.diag['peer_admits'] += 1
                self.switched.add(p)
        else:
            ok = home
        if ok:
            self.missed.pop(u,None)
        else:
            self.missed[u] = p,self.tick,n+1
        return ok


class AlertQueue(peer.Network):
    """At the export origin only, yield one expiring best-effort sample to an alert."""
    def enqueue(self,site,key,at):
        i,reply = key
        item = self.offers[i]
        jobs = self.queue[site]
        if (site==peer.A and not reply and item.kind=='alert' and key not in jobs
                and len(jobs)==peer.QUEUE_SIZE and at<self.expires[i]
                and peer.permitted(item.kind,item.dst)):
            # No forwarded custody, user message, receipt, group or urgent
            # object is eligible. No overflow buffer. Count the sample even
            # if it previously got through and only its feedback was lost.
            victim = min((k for k in jobs if not k[1] and self.offers[k[0]].kind=='sample'),
                         key=lambda k:(self.expires[k[0]],k),default=None)
            if victim is not None:
                del jobs[victim]
                self.c['yielded'] += 1
        return super().enqueue(site,key,at)


def trial(job):
    mix,seed,policy,draw,alerts,urgent = job
    extra = {}
    old = w.metrics

    class Candidate(PairedMap):
        threshold = SCENARIOS[policy]
        realization = draw
        mr_limit = LIMITS.get(policy)
        mr_diversity = policy in LIMITS
        quiet = policy in INDEXED

    def measure(m):
        assert m.mr_diversity==(policy in LIMITS)
        assert m.mr_diversity or not m.diag['mr_rx']
        result = old(m)
        c = result['counts']
        extra.update({k:c.get(k,0) for k in FIELDS})
        extra.update({k:result[k] for k in ('samples_trace','priority_trace','groups_trace')})
        extra.update({k:m.diag[k] for k in ('maps','pool_tx','pool_collisions','peer_checks','peer_admits','mr_rx','mr_skipped')})
        extra.update(dl_peak=m.qcounts['dl_peak'],copies=m.listen_stats['copies_sent'])
        scored = {p for p in m.alarms if START<=p.born<END}
        extra.update(rescued=len(m.switched & scored & m.alarm_done.keys()),
                     mr_first=sum(m.home[p.sender] in w.t.HUBS for p in scored & m.first_via_peer),
                     via_peer=len(m.switched & scored & m.first_via_peer),
                     silent=sum(not m.attempts[p] and p not in m.ups for p in scored))
        assert c['q_peak']<=192 and m.qcounts['dl_peak']<=192 and c['peak_us']<=1800*S
        return result

    class Border(AlertQueue if policy=='reclaim' else peer.Network):
        def score(self):
            extra['yielded'] = self.c['yielded']
            return super().score()

    with (patch.object(w,'Service',Candidate), patch.object(w,'metrics',measure),
          patch.object(peer,'Network',Border)):
        cfg = peer.Municipal(backup=True,alert_slots=alerts,urgent_slots=urgent)
        row, = peer.municipal_trial((mix,seed,(('priority',cfg),)))
    assert row['queue_peak']<=192 and row['alert_n']==768 and not row['routine_detour']
    assert row['alert_proof180']<=row['alert_180']<=row['alert_ready']<=2*extra['alarm180']
    yielded = extra.pop('yielded')
    return dict(policy=policy,draw=draw,yielded=yielded,**row,
                **{'native_'+k:v for k,v in extra.items()})


def inspect(job,client):
    """Print each simulated incident and receipt in seconds from the source timestamp."""
    original_map = PairedMap.map_heard
    original_source = peer.source
    original_score = peer.Network.score

    def elapsed(at,p):
        return '-' if at is None else f'{(at-p.born)/S:.3f}'

    def watch(m,p,site,role,second):
        before = m.diag['peer_checks']
        ok = original_map(m,p,site,role,second)
        if p.sender==client and START<=p.born<END:
            receiver = site if m.diag['peer_checks']==before else m.partner[site]
            print('map',p.born,'tick',m.tick,'cell',receiver,'heard',int(ok),
                  'missed QK',int(m.radio.no_timing[client]==m.tick))
        return ok

    def source(m):
        for p in sorted(m.alarms,key=lambda p:p.born):
            if p.sender==client and START<=p.born<END:
                i = m.home[client]
                print('source',p.born,'cell',i,'partner',m.partner[i],
                      'estimated margin dB',round(m.radio.estimate[client],2),
                      'SF10 attempts',m.attempts[p],'direct',elapsed(m.direct.get(p),p),
                      'relayed',elapsed(m.remote.get(p),p),'collected',elapsed(m.alarm_done.get(p),p))
        yield from original_source(m)

    def report(m):
        for i,o in enumerate(m.offers):
            if o.kind=='alert' and o.origin==client and START<=o.born<END:
                print('desk',o.born,'region',o.dst.region,'ready',elapsed(o.ready,o),
                      'arrived',elapsed(m.arrival.get(i),o),'receipt',elapsed(m.proof.get(i),o))
        return original_score(m)

    with (patch.object(PairedMap,'map_heard',watch), patch.object(peer,'source',source),
          patch.object(peer.Network,'score',report)):
        return trial(job)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--mix',nargs='+',choices=MIXES,default=MIXES)
    p.add_argument('--seeds',nargs='+',type=int,default=SEEDS)
    p.add_argument('--policies',nargs='+',choices=SCENARIOS,default=['current','quiet','deficit','reclaim'])
    p.add_argument('--draws',nargs='+',type=int,default=[0],
                   help='Vary only the partner map for policies with calendar-indexed noise')
    p.add_argument('--reserve',nargs=2,type=int,default=(32,24),metavar=('ALERT','URGENT'),
                   help='Carve out reserves from one queue of 192 entries')
    p.add_argument('--inspect',type=int,metavar='CLIENT',help='Trace one synthetic sender for one job')
    p.add_argument('--workers',type=int,default=4)
    a=p.parse_args()
    if min(a.draws)<0 or (a.draws!=[0] and set(a.policies).difference(INDEXED)):
        p.error('Extra nonnegative map draws require a calendar-indexed policy')
    if min(a.reserve)<=0 or sum(a.reserve)>=peer.QUEUE_SIZE:
        p.error('Use positive reserves within the fixed peer queue')
    jobs=[(*row,*a.reserve) for row in product(a.mix,a.seeds,a.policies,a.draws)]
    if not __debug__ or len(set(jobs))!=len(jobs) or a.workers<1:
        p.error('Use distinct trials, assertions and a positive worker count')
    if a.inspect is not None:
        if len(jobs)!=1:
            p.error('Use one mix, seed, policy and draw with --inspect')
        with a.out.open('x',newline='') as f:
            r = inspect(jobs[0],a.inspect)
            writer = csv.DictWriter(f,fieldnames=r,lineterminator='\n')
            writer.writeheader()
            writer.writerow(r)
        return
    with a.out.open('x',newline='') as f, Pool(a.workers) as pool:
        for j,r in enumerate(pool.imap(trial,jobs)):
            if j==0:
                writer=csv.DictWriter(f,fieldnames=r,lineterminator='\n')
                writer.writeheader()
            writer.writerow(r)
            f.flush()
            print(j+1,*jobs[j],*[r[k] for k in ('native_peer_checks','native_peer_admits','native_via_peer',
                    'alert_proof180','native_all_verified','native_fresh')],flush=True)


if __name__=='__main__':
    main()
