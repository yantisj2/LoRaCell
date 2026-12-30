#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived data CC BY 4.0.
"""Passive QK Cell v1 access accounting and a separate one-uplink contention model."""
import argparse
from collections import Counter
from math import exp,log1p

import qk_simplify as v1
from qk_simplify import b,conv,sb

ROLES = ('SR','MR','LR')
SITE = ('grant','page','mgmt','down','relay')
ACCESS = ('scheduled','leased','shared')


class Observer(v1.GrantAudit):
    """Read ledger differences only. No extra channel draws or grant checks."""
    def select(self,*args):
        self.audit_access = {r:Counter() for r in ROLES}
        return super().select(*args)

    def tx(self,site,us,key):
        before = self.air[site]
        super().tx(site,us,key)
        self.audit_access[self.cells[site]['role']][key] += self.air[site]-before

    def record(self,u,lane,before,collision):
        elapsed = self.stats['client_us']-before
        if not elapsed:
            return
        c = self.audit_access[self.cells[self.home[u]]['role']]
        c[lane] += 1
        c[lane+'_us'] += elapsed
        if collision:
            assert lane=='shared' and not self.decoded
            c['collisions'] += 1
            c['collision_us'] += elapsed
        elif self.decoded:
            c[lane+'_decoded'] += 1

    def upload(self,u,*args,**opts):
        before = self.stats['client_us']
        super().upload(u,*args,**opts)
        lane = 'scheduled' if opts.get('primary') else 'leased' if opts.get('leased') else 'shared'
        self.record(u,lane,before,opts.get('collision',False))

    def leased_batch(self,u,*args):
        before = self.stats['client_us']
        self.decoded = False
        super().leased_batch(u,*args)
        self.record(u,'leased',before,False)


def audit(m):
    total = sum(m.audit_access.values(),Counter())
    assert all(total[k]==m.stats[k+'_us'] for k in SITE)
    assert sum(total[k+'_us'] for k in ACCESS)==m.stats['client_us']
    assert total['collisions']==m.stats['collision_attempts']
    assert m.stats['uplink_loss']==sum(total[k]-total[k+'_decoded'] for k in ACCESS)-total['collisions']
    for r,c in m.audit_access.items():
        c['hours'] = m.a.hours*len(m.sites[r])
        c['listener_hours'] = m.stats['listener_hours']
        c['complete_hours'] = m.stats['complete_hours']
    return m.audit_access


def trial(work,seed):
    burst = 6 if work in ('resident','busy','few') else 12
    m = conv.scenario('dense','double',seed,simulation=Observer).select(work,'packed',burst)
    m.run().summary()
    return audit(m)


def summarize(work,seeds,samples):
    for role in ROLES:
        c = sum((s[role] for s in samples),Counter())
        hour = c['hours']*b.SECOND
        air = sum(c[k] for k in SITE)
        management = c['grant']+c['page']+c['mgmt']
        row = dict(work=work,role=role,seeds=' '.join(map(str,seeds)),site_hours=c['hours'],
                   site_tx_s_h=round(air/hour,4),control_s_h=round(management/hour,4),
                   control_pct=b.pct(management,air),
                   network_complete_listener_h=c['complete_hours'],network_listener_h=c['listener_hours'],
                   network_gap_free_pct=b.pct(c['complete_hours'],c['listener_hours']))
        for k in SITE:
            row[k+'_s_h'] = round(c[k]/hour,4)
        for k in ACCESS:
            row[k+'_attempts'] = c[k]
            row[k+'_decoded'] = c[k+'_decoded']
            row[k+'_pct'] = b.pct(c[k+'_decoded'],c[k])
            row[k+'_s_h'] = round(c[k+'_us']/hour,4)
        row.update(colliding_attempts=c['collisions'],collision_pct=b.pct(c['collisions'],c['shared']),
                   colliding_client_s_h=round(c['collision_us']/hour,4),license=sb.idle.LICENSE)
        yield row


def layout():
    """Count calendar reservations across the 18 phases of one serialized branch."""
    totals = Counter()
    for events,frame in v1.shapes():
        grants = sum(frame['grant_budget_us'].values())
        totals['grant reservations'] += grants
        totals['control timing and guards'] += frame['start_us']-grants
        totals['end margin'] += b.BEAT-frame['close_us']
        for kind,role,start,n,width in events:
            totals[kind] += n*width
    assert sum(totals.values())==18*b.BEAT
    for kind,t in totals.items():
        yield dict(segment=kind,s_h=round(20*t/b.SECOND,6),pct=b.pct(t,18*b.BEAT),
                   license=sb.idle.LICENSE)


def contention(sf,size,offered,grant_loss=.05,guard_us=30000):
    """Independent equal-length Poisson attempts on one logical receiver.

    Keep the same per-attempt noncollision RF success. One slot time includes
    a guard for slotted access. Dedicated access here has enough reservations.
    """
    if not 0<=grant_loss<1 or offered<0 or guard_us<0:
        raise ValueError('invalid loss, traffic or guard')
    t = b.q.rf(sf,size)/b.SECOND
    slot = t+guard_us/b.SECOND
    rate = offered/3600
    if rate*slot>1:
        raise ValueError('insufficient dedicated slots')
    return dict(sf=sf,bytes=size,attempts_h=offered,rf_ms=round(1000*t,4),grant_loss=grant_loss,
                aloha_pct=round(90*exp(-2*rate*t),4),
                slotted_pct=round(90*exp(-rate*slot),4),
                dedicated_pct=round(90*(1-grant_loss),4),
                equal_aloha_h=round(-3600*log1p(-grant_loss)/(2*t),2),
                equal_slotted_h=round(-3600*log1p(-grant_loss)/slot,2),license=sb.idle.LICENSE)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work',nargs='+',choices=v1.WORK,default=['resident'])
    p.add_argument('--seeds',type=int,nargs='+',default=sb.s.ctl.SEEDS)
    modes = p.add_mutually_exclusive_group()
    modes.add_argument('--contention',action='store_true')
    modes.add_argument('--layout',action='store_true')
    p.add_argument('--grant-loss',type=float,default=.05,help='contention model only')
    a = p.parse_args()
    if len(set(a.seeds))!=len(a.seeds):
        p.error('use distinct seeds')
    if a.contention:
        rows = (contention(sf,40,n,a.grant_loss) for sf,n in [(5,1920),(7,960),(9,480),(9,2400),(10,480)])
    elif a.layout:
        rows = layout()
    else:
        def ledger():
            for work in a.work:
                samples = [trial(work,s) for s in a.seeds]
                yield from summarize(work,a.seeds,samples)
        rows = ledger()
    sb.idle.write(rows)


if __name__=='__main__':
    main()
