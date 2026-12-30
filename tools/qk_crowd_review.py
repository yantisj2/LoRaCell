#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Generated data CC BY 4.0.
"""Isolated pressure test outside v1. Reuse a single SR assignment in a crowd."""
import argparse
from collections import Counter

from qk_access_review import Observer,audit,b,conv,sb
from qk_policy import repeat_delay


class OneLease(Observer):
    def prepare(self,beat):
        super().prepare(beat)
        self.added = set()
        for i,assigned in self.allocated.items():
            if assigned:
                continue
            # Reuse the most recent still-valid demand lease. Never look at
            # the undelivered client queue, or use a new same-beat request.
            active = [u for u,end in self.talk[i].items() if end>=self.tick]
            if not active:
                continue
            u = min(active,key=lambda u:(-self.last[u],u))
            assigned[u] = 0 if self.radio.estimate[u]<6 else self.layout.edge
            self.added.add(i)
            if u in self.primary:
                self.dual.add(u)
            self.stats['extra_assignments'] += 1


class AccessOnly(OneLease):
    def extra_copy(self,d):
        # The extra assignment should not also trigger site-wide rapid repeats.
        if d.site not in self.added or d.post.topic not in sb.PRIVATE:
            return super().extra_copy(d)
        delay = repeat_delay(d.post.topic,True,d.copies,d.cold,
                             self.radio.estimate[sb.target(d)]<6,False)
        if delay is None:
            return False
        self.enqueue_dl(d,(self.tick+delay)*b.BEAT,1)
        return True


def trial(work,seed,variant):
    cls = {'v1':Observer,'one':OneLease,'access':AccessOnly}[variant]
    m = conv.scenario('dense','double',seed,simulation=cls).select(work,'packed',6)
    m.run().summary()
    counts = audit(m)['SR'].copy()
    counts.update(m.result()['SR']['counts'])
    counts.update({k:m.stats[k] for k in ('samples','sensor_core','regional_wanted','extra_assignments')})
    counts['regional'] = len(m.lat['regional'])
    return counts


def row(work,variant,counts):
    c = sum(counts,Counter())
    return dict(work=work,variant=variant,populations=len(counts),offers=c['offers'],
                delivered=c['delivered'],by10_pct=b.pct(c['by10'],c['offers']),
                by60_pct=b.pct(c['by60'],c['offers']),delivery_pct=b.pct(c['delivered'],c['offers']),
                overflow=c['overflow'],leased_tx=c['leased'],shared_tx=c['shared'],
                shared_collision_pct=b.pct(c['collisions'],c['shared']),
                sr_down_pct=b.pct(c['down_tx'],2120*c['hours']//2),
                network_sensor_pct=b.pct(c['sensor_core'],c['samples']),
                network_regional_pct=b.pct(c['regional'],c['regional_wanted']),license=sb.idle.LICENSE)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seeds',type=int,nargs='+',default=sb.s.SEEDS)
    a = p.parse_args()
    if len(a.seeds)!=len(set(a.seeds)):
        p.error('use distinct seeds')
    sb.idle.write(row(w,v,[trial(w,s,v) for s in a.seeds])
                  for w in ('resident','busy') for v in ('v1','one','access'))


if __name__=='__main__':
    main()
