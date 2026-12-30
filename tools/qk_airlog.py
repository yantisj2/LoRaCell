#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Attribute simulated QK LoRa transmitter time without counting shared packets twice."""
import argparse
from collections import Counter
import csv
import sys

import qk_beats as b
import qk_conversations as c
import qk_capacity


def traffic(post):
    if post.topic=='weather':
        return 'weather'
    return 'group' if post.topic in b.TOPICS else 'private'


class Ledger:
    def __init__(self):
        self.tx = Counter()
        self.seen = set()
        self.base = Counter()

    def attempt(self,key):
        if key in self.seen:
            return 'retry'
        self.seen.add(key)
        return 'first'

    def split(self,link,total,parts):
        """Share whole packet costs by carried bytes, closing to integer us."""
        weights = sum(p[2] for p in parts)
        paid = cumulative = 0
        for kind,attempt,weight in parts:
            cumulative += weight
            due = (total*cumulative+weights//2)//weights
            self.tx[link,kind,attempt] += due-paid
            paid = due
        assert paid==total

    def uplink(self,u,sf,us,posts,readings,mask,duplicate=False):
        parts = []
        for p in posts:
            stage = self.attempt(('U',p.serial))
            if duplicate:
                assert stage=='retry'
                stage = 'blind'
            parts.append((traffic(p),stage,40))
        for born in readings:
            parts.append(('sensor',self.attempt(('U',u,born)),16))
        if mask:
            parts.append(('feedback','gap',8))
        self.base['uplink'] += b.q.rf(sf,24)
        self.split('uplink',us,parts)

    def relay(self,edge,sf,size,batch):
        # The relay always transmits its 24 B status, even with no payload.
        status = b.q.rf(sf,24)
        self.tx['relay','control','status'] += status
        parts = []
        for _,_,chat,_,body in batch:
            kind = traffic(body[0]) if chat else 'sensor'
            key = ('R',edge,body[0].serial if chat else body)
            parts.append((kind,self.attempt(key),48 if chat else 24))
        assert 24+sum(p[2] for p in parts)==size
        self.split('relay',b.q.rf(sf,size)-status,parts)

    def downlink(self,sf,us,batch):
        parts = []
        for pri,d in batch:
            kind = traffic(d.post)
            attempt = 'first' if not d.copies else ('repair' if pri==2 else 'planned')
            parts.append((kind,attempt,40))
        self.base['downlink'] += b.q.rf(sf,28 if len(batch)==2 else 24)
        self.split('downlink',us,parts)

    def finish(self,sim):
        for k in ('grant','page','mgmt'):
            self.tx['tower','control',k] = sim.stats[k+'_us']
        for link,k in [('uplink','client'),('relay','relay'),('downlink','down')]:
            assert sum(v for (leg,_,_),v in self.tx.items() if leg==link)==sim.stats[k+'_us']
        assert sum(v for (leg,_,_),v in self.tx.items() if leg!='uplink')==sum(
            sim.stats[k+'_us'] for k in ('grant','page','mgmt','down','relay'))
        return self.tx


def reserved(layout):
    events,frame = c.timeline(layout)
    result = Counter(control_window=frame['start_us']*18,unallocated=(b.BEAT-frame['close_us'])*18)
    fall = Counter()
    for k,r,t,n,w in events:
        if k=='F':
            fall[r] += n
        if k=='P':
            result['mixed_primary'] += 16*n*w
            result['management'] += 2*n*w
        elif k=='R':
            result['shared_relay'] += 18*n*w
        elif k=='S':
            result['sensor_recovery'] += 18*n*w
        elif k=='F' and fall[r]==1:
            result['shared_fallback'] += 18*n*w
        else:
            result['express_and_downlink'] += 18*n*w
    assert sum(result.values())==18*b.BEAT
    return {k:round(v/18/b.SECOND,6) for k,v in result.items()}


def summarize(workload,label,seeds,factor):
    tx,base = Counter(),Counter()
    hours = 0
    for seed in seeds:
        sim = c.scenario(workload,label,seed)
        if factor!=1:
            qk_capacity.multiply(sim,factor)
        sim.airlog = Ledger()
        sim.run().summary()
        tx.update(sim.airlog.finish(sim))
        base.update(sim.airlog.base)
        hours += sim.a.hours
    total = sum(tx.values())
    for (leg,kind,stage),amount in sorted(tx.items()):
        yield dict(workload=workload,layout=label,factor=factor,hours=hours,
                   seeds=' '.join(map(str,seeds)),link=leg,traffic=kind,stage=stage,
                   tx_us=amount,network_s_h=round(amount/hours/b.SECOND,6),
                   cell_s_h=round(amount/hours/24/b.SECOND,6),share_pct=b.pct(amount,total),
                   license='CC BY 4.0, Jonathan Yantis')
    print(workload,label,'nonadditive access framing s/cell/h',
          {k:round(v/hours/24/b.SECOND,4) for k,v in base.items()},
          'reserved s/beat',reserved(c.CASES[label]),file=sys.stderr)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('workload',choices=('hot','cross','wide','dense'))
    p.add_argument('--cases',nargs='+',choices=tuple(c.CASES),default=['double'])
    p.add_argument('--seeds',nargs='+',type=int,default=c.sweep.SEEDS)
    p.add_argument('--factor',type=float,default=1.)
    a = p.parse_args()
    if not 1<=a.factor<=10:
        p.error('invalid multiplier')
    writer = None
    for label in a.cases:
        for row in summarize(a.workload,label,a.seeds,a.factor):
            if not writer:
                writer = csv.DictWriter(sys.stdout,fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)


if __name__=='__main__':
    main()
