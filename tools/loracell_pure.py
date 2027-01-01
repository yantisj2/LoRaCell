#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation tables CC BY 4.0.
"""Dedicated LoRa gateway backbone. Compare gateway ingress to real simulated edge traffic."""
import argparse
from collections import Counter,defaultdict
from multiprocessing import Pool
from pathlib import Path
from random import Random
from unittest.mock import patch

import loracell_compat as base
import loracell_migration as migration
from loracell_core_sync import save

B,S,H=base.B,base.S,base.H
START=base.START
WINDOW=900*S
PLANS=('sparse','wide','compact','split','splitwide')
RATES=(1200,2400,4800,9600,14400,19200,24000,28800,38400,57600)
LOADS=('normal','surge','packed','event')


def layout(n,plan):
    # The odd sites transmit first on both lanes. Even sites answer.
    # Simultaneous pairs at a site always use different boards.
    if n not in (2,3,4) or plan not in PLANS:
        raise ValueError('Unknown topology or schedule')
    groups=[[(1,0)],[]]
    if n>=3:
        groups[1].append((1,2))
    if n==4:
        groups[0].append((3,2))
        groups[1].append((3,0))
    split=plan in ('split','splitwide')
    if n==2 and split:
        groups[1].append((1,0))
    compact=plan in ('compact','split')
    size=128 if compact else 216
    duration=250000 if compact else 410000
    rounds=(20 if compact else 12) if plan!='sparse' else (1 if n==2 else 2)
    span=base.rf(9,size)
    assert span+base.GUARD<=duration and rounds*duration*2<=B
    assert span*rounds*360<=1800*S and span<=400000
    calendars=[]
    for j in range(rounds):
        active=(0,1) if split else (0,) if n==2 else (j%2,)
        for turn in range(2):
            touched=set()
            for g in active:
                for a,b in groups[g]:
                    assert not {(a,g),(b,g)}&touched
                    touched.update([(a,g),(b,g)])
                    x,y=(b,a) if turn else (a,b)
                    at=j*B//rounds+turn*duration
                    calendars.append((at,x,y,g==1 and split,size))
    boards=n if not split else {2:4,3:4,4:8}[n]
    assert len({(x,k) for _,x,y,k,z in calendars})==boards
    return boards,calendars


def turns(n,plan,start,stop):
    _,pattern=layout(n,plan)
    for beat in range(start,stop,B):
        for offset,x,y,extra,size in pattern:
            yield base.Slot(beat+offset,x,y,0,False,extra,size)


def sites(n,members=24):
    return (members,)*n+(0,)*(4-n)


class Ingress(base.Trial):
    """Start with original records already available at the ingress gateway.
    Stop after destination Wi-Fi handoff. No handset, fabricated ACK or retry.
    """
    def __init__(self,*args):
        super().__init__(*args)
        self.caches={g:{} for g in self.gateways}

    def originate(self,p,attempt):
        x=base.site(p.src)
        self.ingress=self.caches[x]  # One duplicate table per ingress gateway.
        self.export(x,(base.site(p.dst),),p,False)

    def exit(self,x,p,ack):
        assert not ack and x==base.site(p.dst) and p.key not in self.delivered
        self.delivered[p.key]=self.now

    def score(self,posts):
        assert len(self.sent_once)==self.c['hop_copies'] and not self.c['unbound']
        assert self.queue_peak<=base.QUEUE and not self.c['oversize']
        return self.c


def ingress(n,mode,plan,rate,seed):
    # One minute of warmup lets duplicate suppression and all TTLs fill.
    # Offered traffic is balanced in expectation with random direction/size.
    begin=START-60*S
    stop=START+WINDOW+40*S
    rng=Random(seed)
    posts=[]
    for at,length in [(begin,60*S),(START,WINDOW)]:
        for _ in range(rate*length//H):
            a=rng.randrange(n)
            b=(a+rng.randrange(1,n))%n
            posts.append(base.Offer(len(posts),at+rng.randrange(length),10+64*a,10+64*b,
                                    rng.choice((16,16,16,32,64))))
    m=Ingress(mode,sites(n), 'shared',seed)
    # No competing route, no handsets, ingress and egress Wi-Fi included.
    c=m.run(posts,turns(n,plan,begin,stop))
    assert not c['legacy_frames'] and not c['unbound']
    delays=[m.delivered.get(p.key,base.STOP)-p.born for p in posts if p.born>=START]
    assert len(delays)==rate//4
    return dict(study='ingress',sites=n,mode=mode,plan=plan,load=rate,seed=seed,
                hours=0.25,radios=n+layout(n,plan)[0],offered=len(delays),
                ten=sum(t<=10*S for t in delays),delivered=sum(t<=30*S for t in delays),
                expired=c['expired'],overflow=c['overflow'],cache_full=c['cache_full'],
                link_lost=c['link_lost'],wifi_loss=c['wifi_loss'],hops=c['hop_copies'],
                frames=c['tunnel_frames'],peak_queue=m.queue_peak,rf_us=c['tunnel_us'],
                peak_us=max(m.hot.values(),default=0),account_s=(stop-begin)//S)


def access(n,mode,plan,load,seed):
    # These independent segments have a working legacy path in the reference.
    # The migrated route takes its place. No artificial 0--3 outage.
    with patch.dict(base.SEGMENTS,{'local':sites(n)}),patch.dict(migration.SCALE,{'event':16}):
        legacy=plan=='parallel'
        m=migration.Migration(seed,mode,'local','parallel' if legacy else 'shared',load)
        if not legacy:
            if plan in ('compact','split'):
                m.scheme='isolated'
            for s in turns(n,plan,base.FIRST,base.STOP):
                m.at(s.at,m.turn,s)
        c=m.finish()
    assert not c['oversize'] and not c['unbound']
    return dict(study='edges',sites=n,mode=mode,plan=plan,load=load,seed=seed,hours=2,
                radios=n+(n if n==4 else n-1) if legacy else n+layout(n,plan)[0],
                planned=c['remote']+c['local'],local=c['local'],local_receipts=c['local_verified'],
                offered=c['remote'],ten=c['proof10'],delivered=c['remote_got'],receipts=c['remote_verified'],
                first=c['before_timer'],attempts=c['attempts'],listeners=c['listeners'],heard=c['heard'],
                lost=c['link_lost'],expired=c['expired'],overflow=c['overflow'],cache_full=c['cache_full'],
                peak_queue=m.queue_peak,rf_us=c['tunnel_us'],peak_us=c['peak_added_us'],
                legacy_us=c['legacy_us'],legacy_peak_us=c['peak_legacy_us'],account_s=4*3600)


def job(params):
    study,n,mode,plan,load,seed=params
    # The existing four-site ring chooses a detour during a separate study's
    # cut. Keep healthy static paths here, including for two and three sites.
    with patch.object(base,'OUT',base.STOP+H):
        return (ingress if study=='ingress' else access)(n,mode,plan,load,seed)


def rollup(rows):
    groups=defaultdict(list)
    paired={}
    for r in rows:
        key=tuple(r[k] for k in ('study','sites','mode','load','seed'))
        workload=tuple(r.get(k) for k in ('offered','listeners','planned'))
        assert paired.setdefault(key,workload)==workload
        groups[key[:-1]+(r['plan'],)].append(r)
    for (study,n,mode,load,plan),arms in groups.items():
        def total(k):
            return sum(r[k] for r in arms)
        def pct(k,d='offered'):
            return round(100*total(k)/total(d),3)
        hours=total('hours')
        assert len({r['seed'] for r in arms})==len(arms)
        result=dict(sites=n,mode=mode,load=load,plan=plan,radios=arms[0]['radios'],
                    seeds=len(arms),hours=hours,offered=total('offered'),
                    offered_h=round(total('offered')/hours,1),delivered=total('delivered'),
                    delivered_h=round(total('delivered')/hours,1),delivered_pct=pct('delivered'),
                    ten_pct=pct('ten'),expired=total('expired'),overflow=total('overflow'),
                    cache_full=total('cache_full'),peak_queue=max(r['peak_queue'] for r in arms),
                    rf_s_h=round(total('rf_us')*3600/S/total('account_s'),2),
                    worst_board_s_h=round(max(r['peak_us']*3600/S/r['account_s'] for r in arms),2))
        if study=='edges':
            result.update(planned_h=round(total('planned')/hours,1),confirmed=total('receipts'),
                          confirmed_h=round(total('receipts')/hours,1),confirmed_pct=pct('receipts'),
                          local_pct=pct('local_receipts','local'),first_pct=pct('first'),
                          group_pct=pct('heard','listeners'),listeners=total('listeners'),
                          attempts_per_dm=round(total('attempts')/total('offered'),3),
                          legacy_peak_s_h=round(max(r['legacy_peak_us'] for r in arms)/(4*S),2))
        yield result


def legacy_backhaul(argv):
    """One fixed gateway per site. Compare matched dedicated LoRa backhaul layouts."""
    cli = argparse.ArgumentParser(prog="simulate.py legacy-backhaul", description=legacy_backhaul.__doc__)
    profiles = {"meshcore": "us", "meshtastic": "mediumfast"}
    cli.add_argument("--protocol", choices=profiles, required=True)
    cli.add_argument("--sites", type=int, choices=(2, 3, 4), default=3,
                     help="2 direct, 3 hub and spokes, 4 ring")
    cli.add_argument("--plans", choices=PLANS, nargs="+", default=["wide", "splitwide"])
    cli.add_argument("--seeds", type=int, nargs="+", default=[61305])
    traffic = cli.add_mutually_exclusive_group()
    traffic.add_argument("--load", choices=LOADS, help="handset workload, default normal")
    traffic.add_argument("--ingress", type=int, choices=RATES,
                         help="inject this many records per hour at gateways, without handsets")
    a = cli.parse_args(argv)
    if not __debug__ or len(set(a.plans)) != len(a.plans) or len(set(a.seeds)) != len(a.seeds):
        cli.error("Require assertions and distinct plans and seeds")
    study = "ingress" if a.ingress else "edges"
    load = a.ingress or a.load or "normal"
    mode = profiles[a.protocol]
    rows = [job((study, a.sites, mode, plan, load, seed)) for plan in a.plans for seed in a.seeds]
    print(f"Dedicated legacy backhaul · {a.sites} sites · {a.protocol} ({mode}) · {len(a.seeds)} seed(s)")
    print("Local Wi-Fi, inter-site LoRa, one authorized legacy route, no native access traffic.")
    if a.ingress:
        print("Gateway deliveries within 30 seconds. No handset or receipt traffic.")
    else:
        print("Cross-site handset DMs within 60 seconds. Only a returned recipient receipt confirms.")
    for row in rollup(rows):
        result = (f"{row['plan']:<10} {row['radios']} radios · {row['offered_h']:,.1f} offered/h · "
                  f"{row['delivered_h']:,.1f} delivered/h")
        if a.ingress:
            result += f" · {row['ten_pct']:.2f}% delivered in 10s"
        else:
            result += f" · {row['ten_pct']:.2f}% confirmed in 10s · {row['confirmed_pct']:.2f}% in 60s"
        print(result)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    cli.add_argument('--workers',type=int,default=4)
    cli.add_argument('--seeds',type=int,default=4)
    cli.add_argument('--study',choices=('edges','ingress','both'),default='both')
    a=cli.parse_args()
    if not __debug__ or a.seeds<1 or a.workers<1:
        cli.error('Positive seed and worker counts, assertions required')
    a.output.mkdir()
    with Pool(a.workers,maxtasksperchild=50) as pool:
        for study,loads,profiles in [('ingress',RATES,PLANS),('edges',LOADS,('parallel',*PLANS))]:
            if a.study not in ('both',study):
                continue
            jobs=[(study,n,m,p,x,seed) for n in (2,3,4) for m in base.MODES for x in loads
                  for p in profiles for seed in range(61305,61305+a.seeds)]
            rows=list(pool.imap(job,jobs,chunksize=3))
            save(a.output/(study+'-seeds.csv'),rows)
            save(a.output/(study+'.csv'),rollup(rows))
            print(study,len(rows),flush=True)


if __name__=='__main__':
    main()
