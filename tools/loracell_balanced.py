# Copyright (c) 2026 Jonathan Yantis. MIT. Results CC BY 4.0.
"""Five-second service with bounded queue repair. No faster source probes."""
import argparse
from collections import Counter
from contextlib import contextmanager
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

from loracell_beat_guarded import spare
from loracell_beat_stress import five, SEEDS, LOADS, GRAPHS, S, t
from loracell_windows import START, END

NORMAL = five.w.next_packet
OPTIONS = ('pilot','idle','balanced')


def balanced(q,now,cut,c):
    link = q.custody
    # A new urgent item can outrank an early routine retry. Never bypass
    # a full window, a due urgent parcel, or a 20 s regular timeout.
    if q.fast and any(x[0]<=cut and x[2]>now for x in q.fast):
        due = link.due(cut)
        if (due and cut-due.sent<20*S and link.seq-min(link.pending)<8
                and not any(q.urgent(x[-1]) for x in due.items)):
            c['urgent_bypass'] += 1
            with patch.object(link,'due',lambda cutoff:None):
                return NORMAL(q,now,cut,c)
    packet = NORMAL(q,now,cut,c)
    if packet or not link.pending:
        return packet
    # Preserve all new traffic. At most one opportunistic copy per sequence.
    if not hasattr(q,'echoed'):
        q.echoed = set()
    q.echoed.intersection_update(link.pending)
    ready = []
    for seq,item in link.pending.items():
        if seq in q.echoed:
            continue
        live = [x for x in item.items if x[2]>now]
        urgent = any(q.urgent(x[-1]) for x in live)
        group = any(x[1]==t.tr.GROUP for x in live)
        if not urgent and not any(x[1]!=t.tr.SENSOR for x in live):
            continue
        if cut-item.sent >= (5 if urgent or group else 10)*S:
            ready.append((not urgent,not group,item.sent,seq))
    if not ready:
        return None
    seq = min(ready)[-1]
    q.echoed.add(seq)
    c['idle_echo'] += 1
    return link.pending[seq]


@contextmanager
def policy(name):
    if name not in OPTIONS:
        raise ValueError(name)
    def idle(q,now,cut,c):
        return spare(q,now,cut,c,5*S,NORMAL)
    with patch.object(five.w,'next_packet',dict(pilot=NORMAL,idle=idle,balanced=balanced)[name]):
        yield


def run(job):
    root,name,load,mode,graph,seed = job
    row = simulate(root/name,name,load,mode,graph,seed)
    return name,load,mode,graph,seed,row['counts']['alarm180']


def simulate(folder,name,load,mode,graph,seed):
    w = five.w
    original,measure = w.Service.receive_down,w.metrics
    listeners = Counter()

    def receive(self,delivery,pri,now,*args):
        p = delivery.post
        before = len(p.heard)
        result = original(self,delivery,pri,now,*args)
        if p.topic=='regional' and START<=p.born<END and len(p.heard)>before:
            listeners[(now-p.born+99999)//100000] += len(p.heard)-before
        return result

    def metrics(m):
        row = measure(m)
        c,h = row['counts'],row['hist']
        h['regional'] = listeners
        assert sum(listeners.values())==c['regional_heard']
        for p in m.alarms|m.urgent_posts:
            if not START<=p.born<END:
                continue
            if p in m.alarms:
                tag,arrival = 'alarm',m.alarm_done.get(p,p.expires)
            else:
                ack = m.receipts.get(p)
                tag,arrival = 'urgent',m.done.get(ack.serial,p.expires) if ack else p.expires
                if arrival<p.expires:
                    assert ack.heard=={p.sender} and m.done[p.serial]<arrival
            if arrival<p.expires:
                h[tag][(arrival-p.born+99999)//100000] += 1
        assert sum(h['urgent'].values())==c['urgent_verified']
        assert sum(n for a,n in h['alarm'].items() if a<=1800)==c['alarm180']
        for k in ('urgent_bypass','idle_echo','retry'):
            c[k] = m.router.c[k]
        return row

    with policy(name),patch.object(w.Service,'receive_down',receive),patch.object(w,'metrics',metrics),\
            patch.dict(five.LOADS,{'pressure':'double'}):
        return five.run((folder,load,mode,graph,seed))


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--policies',nargs='+',choices=OPTIONS,default=OPTIONS)
    cli.add_argument('--workers',type=int,default=8)
    cli.add_argument('--mode',choices=('priority','sparePlusAuto','sparePlusAutoblind'),default='priority')
    args = cli.parse_args()
    for name in args.policies:
        (args.root/name).mkdir(exist_ok=True,parents=True)
    cases = list(product(GRAPHS,SEEDS,LOADS))+[('ring',s,'pressure') for s in SEEDS]
    if args.mode.endswith('blind'):
        cases = [('ring',SEEDS[0],'busy')]
    jobs = [(args.root,name,l,args.mode,g,s) for g,s,l in cases for name in args.policies]
    with Pool(args.workers) as pool:
        for j,r in enumerate(pool.imap_unordered(run,jobs)):
            print(j+1,len(jobs),*r,flush=True)
