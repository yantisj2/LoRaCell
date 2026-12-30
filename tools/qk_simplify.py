#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Compare smaller QK control implementations against the 90/180 mixed service."""
import argparse
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
import random

import qk_occupancy as occ
from qk_policy import REPRESENTATIVES,grant_size,remember,repeat_delay,selector_bytes,shape_index
from qk_occupancy import b,conv,sb

# Separate fixed geometry from current permission, seats, page and hop selection.
def shapes():
    table = [sb.s.build(sb.s.PLANS['focused'],p) for p in REPRESENTATIVES]
    return [table[shape_index(k)] for k in range(18)]


VARIANTS = ('reference','table','recent','fixed120','single','open','no_private','no_group',
            'four','eight','ack','trim','packed')
WORK = {'resident':(6,'scaled'),'visitors':(7,'scaled'),'busy':(6,'plus50'),
        'few':(6,'scaled'),'edge':(6,'talkers'),'uniform':(6,'six')}


class Study(occ.Occupancy):
    def build_shapes(self):
        return super().build_shapes() if self.variant=='reference' else shapes()

    def select(self,work,variant,burst):
        self.work,self.variant = work,variant
        self.limit = {'four':4,'eight':8,'trim':8,'packed':8}.get(variant)
        self.admit(*WORK[work],burst)
        if variant=='single':
            self.layout = replace(self.layout,pipeline=False,replay=False)
            self.windows[0] = self.layout
        elif variant=='open':
            self.a.lease = 0
        elif variant=='fixed120':
            self.timer,self.hold,self.long_hold = 120,12,0
        return self

    def load(self,rates,pattern,burst,participants=None):
        if self.work=='few':
            # Four random SR peers per venue. Retain ordinary MR and LR.
            for i in self.sites['SR']:
                chosen = [u for u in self.users[i] if u in self.enrolled]
                participants[i] = random.Random(self.a.seed+43341+i).sample(chosen,4)
        return super().load(rates,pattern,burst,participants)

    def reciprocal(self,u,peer,received):
        if self.limit:
            history = self.directions.setdefault(u,{})
            reverse,dropped = remember(history,peer,received,self.tick,self.limit,self.long_hold)
            self.stats['live_evictions'] += dropped
            return reverse
        # Alternative with just two timestamps. A reverse event with any peer
        # is sufficient, so this is deliberately different from same-peer.
        if self.variant=='recent':
            peer = 0
        return super().reciprocal(u,peer,received)

    def extra_copy(self,d):
        if self.variant=='reference':
            return super().extra_copy(d)
        p = d.post
        private = p.topic in sb.PRIVATE
        sr = self.cells[d.site]['role']=='SR'
        delay = repeat_delay(p.topic,sr,d.copies,d.cold,
                             private and self.radio.estimate[sb.target(d)]<6,
                             bool(self.allocated.get(d.site)))
        if delay is None:
            return False
        self.enqueue_dl(d,d.last+1 if delay==0 else (self.tick+delay)*b.BEAT,1)
        return True

    def gaps(self):
        if self.variant in ('no_private','no_group'):
            private = self.variant=='no_private'
            for i,entries in enumerate(self.feedback):
                self.feedback[i] = {d:None for d in entries if (d.post.topic in sb.PRIVATE)!=private}
        super().gaps()


class GrantAudit(Study):
    """Measure winner ID costs. Trim and packed change accounting and feedback."""
    def select(self,*args):
        self.winners = Counter()
        self.depth = {}
        self.sizes = {}
        self.audit_counts = {r:Counter() for r in occ.ROLES}
        return super().select(*args)

    def ul_ok(self,u,sf):
        self.decoded = super().ul_ok(u,sf)
        return self.decoded

    def upload(self,u,*args,**opts):
        self.decoded = False
        super().upload(u,*args,**opts)
        if self.decoded and not opts.get('primary') and not opts.get('leased'):
            self.winners[self.home[u]] += 1

    def tx(self,site,us,key):
        if key=='grant':
            n = self.winners.pop(site,0)
            role = self.cells[site]['role']
            c = self.audit_counts[role]
            packed = self.variant=='packed'
            if self.variant!='ack':
                self.sizes[site],depth = grant_size(role,self.hist[site],n,packed)
                self.depth[site] = depth
                c['trimmed'] += depth<4
                c['two_beats'] += depth==2
            if self.tick%6:
                # Preserve one page byte. Four SR lease IDs, two count bytes.
                # MR/LR use one lease and one count byte. The existing common
                # bitmap names positions. Add one byte per decoded open slot.
                size = (103 if role=='SR' else 99)+selector_bytes(role,sum(self.hist[site])+n,packed)
                sf = self.frame['grant_sf'][role]
                c['compact'] += 1
                c['named'] += n
                c['max_bytes'] = max(size,c['max_bytes'])
                c['over_bytes'] += size>(152 if role=='SR' else 111)
                c['over_rf'] += b.q.rf(sf,size)>self.frame['grant_budget_us'][role]
            else:
                c['full_needing_ids'] += n>0
        super().tx(site,us,key)

    def compact_size(self,site,role):
        if self.variant!='ack':
            return self.sizes[site]
        return super().compact_size(site,role)

    def gaps(self):
        if self.variant=='ack':
            return super().gaps()
        # A missed selector may reappear before it ages out. Never retract
        # a request learned earlier. The omitted selectors are unknown here.
        hidden = []
        for i,entries in enumerate(self.feedback):
            if self.depth[i]==4:
                continue
            c = self.audit_counts[self.cells[i]['role']]
            for d in list(entries):
                age = self.tick-d.last//b.BEAT
                if d.post.topic in sb.PRIVATE and age>self.depth[i]:
                    del entries[d]
                    c['hidden'] += 1
                    if age<4:
                        hidden.append((i,d))
        super().gaps()
        for i,d in hidden:
            self.feedback[i][d] = None


def run(seed,work,variant,burst=6):
    cls = GrantAudit if variant in ('ack','trim','packed') else Study
    sim = conv.scenario('dense','double',seed,simulation=cls).select(work,variant,burst)
    sim.run().summary()
    level,case = WORK[work]
    assert sim.stats['samples']==80*len(sim.enrolled)
    assert len(sim.done)==len(sim.lat['local'])+len(sim.lat['routed'])
    keys = ('regional_wanted','samples','sensor_core','relay_chat_drop','relay_reading_drop',
            'pending_ack','pending_data','retries','client_us','gap_tx','collision_attempts',
            'weak_fresh','event_wanted','weather_wanted','repairs','blind_uplink')
    net = {k:sim.stats[k] for k in keys}
    net.update(sim.radio.sensors)
    for k in b.TOPICS:
        net[k] = len(sim.lat[k])
    net['weak_regional'] = len(sim.radio.lat['weak'])
    net['weak_regional_wanted'] = sum(sim.radio.tier[u]=='weak' and u!=p.sender
        for p in sim.posts if p.topic=='regional' for listeners in p.targets.values() for u in listeners)
    net.update(rx=sim.meter['rx'],checks=sim.meter['checks'],client_hours=4*len(sim.clients),
               enrolled_hours=4*len(sim.enrolled),direction_keys=len(sim.directions))
    if sim.limit:
        net['live_evictions'] = sim.stats['live_evictions']
        net['direction_keys'] = 2*sum(len(x) for x in sim.directions.values())
    result = dict(seed=seed,work=work,variant=variant,rates=occ.traffic(case,level),pattern=case,
                  burst=burst,level=level,stats=sim.result(),network=net,license=sb.idle.LICENSE)
    if cls is GrantAudit:
        result['audit'] = sim.audit_counts
    return result


def same_service(ref,trial):
    """Compare delivered traffic and queues separately from control TX cost."""
    ignore = {'direction_keys','live_evictions'}
    def service(r):
        net = {k:v for k,v in r['network'].items() if k not in ignore}
        groups = {role:(g['latency'],g['windows'],
                        {k:v for k,v in g['counts'].items() if k!='air_us'})
                  for role,g in r['stats'].items()}
        return r['work'],r['burst'],r['seed'],groups,net
    return service(ref)==service(trial)


def combine(runs,refs=None):
    net = sum((Counter(r['network']) for r in runs),Counter())
    first = runs[0]
    matches = sum(same_service(refs[r['seed']],r) for r in runs) if refs else None
    for row in occ.combine(runs):
        row.update(variant=first['variant'],work=first['work'])
        row['service_matches'] = matches
        if first['work']=='few' and row['role']=='SR':
            row['participants'] = 4
        for k in (*b.TOPICS,'weak_regional'):
            row['network_'+k+'_pct'] = b.pct(net[k],net[k+'_wanted'])
        row.update(weak_sensor_pct=b.pct(net['weak_core'],net['weak_samples']),
                   fresh_weak_sensor_pct=b.pct(net['weak_fresh'],net['weak_samples']),
                   rx_s_h=round(net['rx']/b.SECOND/net['client_hours'],3),
                   checks_h=round(net['checks']/net['client_hours'],3),
                   client_tx_s_h=round(net['client_us']/b.SECOND/net['enrolled_hours'],3))
        for k in ('gap_tx','collision_attempts','repairs','blind_uplink','pending_data',
                  'pending_ack','retries','weak_samples','weak_regional_wanted','regional_wanted',
                  'live_evictions'):
            row['network_'+k] = net[k]
        audits = [r['audit'][row['role']] for r in runs if 'audit' in r]
        for k in ('compact','named','over_bytes','over_rf','full_needing_ids','max_bytes',
                  'trimmed','two_beats','hidden'):
            row['audit_'+k] = (max if k=='max_bytes' else sum)(a.get(k,0) for a in audits) if audits else None
        yield row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work',nargs='+',choices=WORK,default=['resident'])
    p.add_argument('--variants',nargs='+',choices=VARIANTS,default=['reference','eight','packed'])
    p.add_argument('--seeds',nargs='+',type=int,default=sb.s.ctl.SEEDS)
    p.add_argument('--burst',type=int,choices=range(19),default=6)
    paths = p.add_mutually_exclusive_group()
    paths.add_argument('--read',type=Path)
    paths.add_argument('--save',type=Path)
    a = p.parse_args()
    if len(set(a.seeds))!=len(a.seeds):
        p.error('use distinct seeds')
    if a.save:
        a.save.mkdir(parents=True,exist_ok=True)
    def rows():
        for work in a.work:
            refs = {}
            for name in sorted(a.variants,key=lambda v:v!='reference'):
                runs = []
                for seed in a.seeds:
                    path = f'{work}_{name}_{a.burst}_{seed}.json'
                    if a.read:
                        r = json.loads((a.read/path).read_text())
                        if (r['work'],r['variant'],r['burst'],r['seed'])!=(work,name,a.burst,seed):
                            p.error('mismatched trial '+path)
                    else:
                        r = run(seed,work,name,a.burst)
                        if a.save:
                            with (a.save/path).open('x') as f:
                                json.dump(r,f,separators=(',',':'))
                    if name=='reference':
                        refs[seed] = r
                    elif name in ('table','ack') and refs:
                        ref = refs[seed]
                        if r['stats']!=ref['stats'] or r['network']!=ref['network']:
                            raise ValueError(f'policy mismatch in {path}')
                    runs.append(r)
                yield from combine(runs,refs)
    sb.idle.write(rows())


if __name__=='__main__':
    main()
