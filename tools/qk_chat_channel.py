#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Generated data CC BY 4.0.
"""One-channel chat sensitivity model. No firmware emulation or hardware access."""
import argparse
from collections import Counter
import csv
from heapq import heappop,heappush
from itertools import count,product
import math
import random
import sys

from qk_cell import rf

RATES = (60,120,180,240,300,450,600,750,900,1050,1200,1350,1500,1650,1800,
         1950,2100,2400,2700,3000,3600,4200,4800,6000,7500,9000,12000)
GAPS = (5,10,15,20,30,45,60,90)
H = 3600
SEEDS = (1710,1711,83171,83172,1953,2492,3781,9440)
PROFILES = ('62.5/38','250/38','500/38','cell')
SENSE = (0,.5,.8)


def study():
    broad = product(PROFILES,(1,2),SENSE,(.98,),(3,),RATES)
    extra = product(('62.5/38','250/38','62.5/54','250/54','cell'),(2,),SENSE,
                    (.95,.98),(3,5),sorted(set(RATES[:-3])|{375,525,675,825,3300,5400}))
    return list(dict.fromkeys((rate,SEEDS,p,h,s,c,n) for block in (broad,extra)
                               for p,h,s,c,n,rate in block if p!='cell' or h==2))


# Air time in seconds. Trace-sized short DM and ACK or a larger encrypted block.
def airtime(bw,size):
    return (32+4.25+8+5*math.ceil((8*size+16)/28))*128/(1000*bw)


def frames(profile,hops):
    if profile=='cell':
        # Unscheduled two-leg control with single QK-sized posts. Illustrative
        # separate 32-byte reverse packets, no grants, leases or batching.
        return [rf(sf,n)/1e6 for sf,n in ((7,64),(8,64),(7,32),(8,32))]
    bw,size = map(float,profile.split('/'))
    return [airtime(bw,n+3*remaining) for n in (size,6) for remaining in reversed(range(hops))]


def simulate(rate,seed,profile='62.5/38',hops=2,sense=.5,clear=.98,tries=3):
    """Four hours, same two scored hours as QK. Delivery triggers the next post."""
    lengths = frames(profile,hops)
    assert len(lengths)==2*hops and 0<=sense<=1 and 0<clear<=1 and tries>=1
    traffic = random.Random(seed+7915)
    rng = random.Random(seed+3982)
    q,seq = [],count()
    active = {}
    result = Counter()
    # Each post stores the current pair, remaining reply gaps and the first
    # decode and returning ACK. Retries share this state across all RF legs.
    def post(t,src,dst,gaps,scored,limit):
        p = [t,src,dst,gaps,scored,limit,None,None]
        heappush(q,(t,1,next(seq),p,0,1))
    for _ in range(round(4*rate/6)):
        src,dst = traffic.sample(range(96),2)
        t = traffic.randrange(4*H*10**6)/1e6
        gaps = tuple(traffic.choice(GAPS) for _ in range(5))
        scored = H<=t<3*H
        if scored:
            result['dialogues'] += 1
        post(t,src,dst,gaps,scored,t+H)
    while q:
        t,start,_,p,leg,num = heappop(q)
        if t>=4*H:
            break
        born,src,dst,gaps,scored,limit,done,ack = p
        # Only the common relay (96) and two selected endpoints forward.
        tx = src if leg==0 else dst if leg==hops else 96
        if start:
            if t>=limit or (leg==0 and ack is not None):
                continue
            if tx in active or (active and rng.random()<sense):
                # Idealized busy indication, with randomized channel recheck.
                until = max(a[0] for a in active.values()) if tx not in active else active[tx][0]
                heappush(q,(until+rng.uniform(.005,.100),1,next(seq),p,leg,num))
                continue
            if leg==0 and num<tries:
                heappush(q,(t+rng.uniform(4,10),1,next(seq),p,0,num+1))
            for a in active.values():
                a[1] = True
            end = t+lengths[leg]
            active[tx] = [end,bool(active)]
            heappush(q,(end,0,next(seq),p,leg,num))
            if H<=t<3*H:
                result['frames'] += 1
                result['air'] += lengths[leg]
                if tx==96:
                    result['relay_air'] += lengths[leg]
            continue
        end,collided = active.pop(tx)
        assert end==t
        if collided:
            result['collided'] += H<=t-lengths[leg]<3*H
            continue
        if t>=limit or rng.random()>=clear:
            continue
        if leg==2*hops-1:
            if ack is None:
                p[7] = t
                result['acked'] += scored
            continue
        if leg==hops-1 and done is None:
            p[6] = t
            result['served'] += H<=t<3*H
            if scored:
                result['delivered'] += 1
                result['in10'] += t-born<=10
                result['in60'] += t-born<=60
                result['complete'] += not gaps
            if gaps:
                post(t+gaps[0],dst,src,gaps[1:],scored,limit)
        delay = .200 if leg==hops-1 else rng.uniform(.100,.300)
        heappush(q,(t+delay,1,next(seq),p,leg+1,num))
    return result


def summary(rate,seeds,profile,hops,sense,clear,tries):
    c = sum((simulate(rate,s,profile,hops,sense,clear,tries) for s in seeds),Counter())
    hours = 2*len(seeds)
    n = 6*c['dialogues']
    assert 0<=c['acked']<=c['delivered']<=n and c['in10']<=c['in60']<=c['delivered']
    pct = lambda x,y: round(100*x/y,4) if y else None
    return dict(profile=profile,legs=hops,sense=sense,clear=clear,tries=tries,
                target_h=rate,seeds=' '.join(map(str,seeds)),planned=n,delivered=c['delivered'],
                in10=c['in10'],in60=c['in60'],complete=c['complete'],acked=c['acked'],
                served_h=round(c['served']/hours,2),in10_pct=pct(c['in10'],n),in60_pct=pct(c['in60'],n),
                delivered_pct=pct(c['delivered'],n),complete_pct=pct(c['complete'],n/6),
                acked_pct=pct(c['acked'],n),collision_pct=pct(c['collided'],c['frames']),
                tx_s_h=round(c['air']/hours,2),relay_tx_s_h=round(c['relay_air']/hours,2),
                license='CC BY 4.0 Jonathan Yantis')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profiles',nargs='+',default=PROFILES)
    parser.add_argument('--legs',type=int,nargs='+',default=[1,2],choices=[1,2])
    parser.add_argument('--sense',type=float,nargs='+',default=SENSE)
    parser.add_argument('--clear',type=float,nargs='+',default=[.98])
    parser.add_argument('--tries',type=int,nargs='+',default=[3])
    parser.add_argument('--seeds',type=int,nargs='+',default=SEEDS)
    parser.add_argument('--study',action='store_true',help='use all published cases instead of custom settings')
    parser.add_argument('--rates',type=int,nargs='+',default=RATES)
    parser.add_argument('--workers',type=int,default=1)
    args = parser.parse_args()
    if min(args.rates)<=0 or min(args.tries)<1 or len(set(args.seeds))!=len(args.seeds):
        parser.error('positive rates and tries and unique seeds required')
    jobs = study() if args.study else [(rate,args.seeds,p,h,s,c,n) for p,h,s,c,n,rate in
            product(args.profiles,args.legs,args.sense,args.clear,args.tries,args.rates)
            if (p!='cell' or h==2)]
    if args.workers==1:
        rows = [summary(*j) for j in jobs]
    else:
        from multiprocessing import Pool
        with Pool(args.workers) as pool:
            rows = pool.starmap(summary,jobs,chunksize=1)
    writer = csv.DictWriter(sys.stdout,fieldnames=rows[0],lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


if __name__=='__main__':
    main()
