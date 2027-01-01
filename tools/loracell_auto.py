#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation tables CC BY 4.0.
"""Medium site assignment and serialized management replay. No target or RF access."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from loracell_compat import hop_order, reserved
from loracell_core_sync import save, percentile
from loracell_join_size import host
from qk_cell import rf

S=1_000_000
Q=400_000
BEAT=10*S
PAIR=2*Q
MODES=('four','timed','one-hop','survey','missing','planned','repeat','split','slow2','slow3')
SHAPES=('towns','corridor','dense')
SIZES=(8,12,16,24,32)
# Placement tests assume the operator has approved one trusted LoraCell tree.
# A site with no assigned parent cannot accept descendants.


def mask_check(mode,center=8000):
    mask=reserved(mode,center)
    order=hop_order(61305,mask)
    # 8 ordinary + 8 crossing + 8 previous + 4 aligned trunk + 1 join.
    # Only trunk appointments *fully inside* their quantum are allowed.
    assert rf(9,216)+30000<=Q and 6*PAIR<BEAT
    for tick in range(len(order)):
        positions=list(range(8))
        for i in range(8):
            positions.extend([8+2*i,9+2*i])
        positions.extend(range(24,29))
        choices={order[(tick+i)%len(order)] for i in positions}
        assert len(choices)==len(positions) and choices.isdisjoint(mask)
    return len(order)


def footprint(shape,n,seed):
    # Breadth-first expansion with three arms, or a road in two directions.
    # Dense uses identical parents to towns with all cells in the same footprint.
    rng=Random(seed)
    parents=[-1]
    neighbors=[set() for _ in range(n)]
    for i in range(1,n):
        if shape=='corridor':
            parent=max(0,i-2)
        elif i<=3:
            parent=0
        else:
            parent=1+(i-4)//2
        parents.append(parent)
        neighbors[i].add(parent)
        neighbors[parent].add(i)
    # Random extra RF neighbors. Existence of an interference path alone
    # does not give permission to sponsor or forward for another site.
    if shape=='towns':
        for i in range(n):
            for j in range(i+1,min(i+5,n)):
                if rng.random()<.14:
                    neighbors[i].add(j)
                    neighbors[j].add(i)
    if shape=='dense':
        neighbors=[set(range(n))-{i} for i in range(n)]
    conflicts=[a.union(*(neighbors[k] for k in a))-{i} for i,a in enumerate(neighbors)]
    seen=[set(a) for a in neighbors]
    for i,a in enumerate(conflicts):
        for j in sorted(a):
            if j<i and j not in neighbors[i] and rng.random()>=.10:
                seen[i].add(j)
                seen[j].add(i)
    repeated=[set(a) for a in seen]
    for i,a in enumerate(conflicts):
        for j in sorted(a):
            if j<i and j not in seen[i] and rng.random()>=.01:
                repeated[i].add(j)
                repeated[j].add(i)
    return parents,neighbors,conflicts,seen,repeated


def color(graph,limit=8):
    # Planning pass for a NEW installation. Keep the anchor on position 0.
    # Prioritize high saturation and degree, then choose the lowest free color.
    # Never silently change a running node to make another one fit.
    colors={0:0}
    remaining=set(range(1,len(graph)))
    while remaining:
        used={i:{colors[j] for j in graph[i] if j in colors} for i in remaining}
        node=max(remaining,key=lambda i:(len(used[i]),len(graph[i]),-i))
        free=set(range(limit))-used[node]
        if free:
            colors[node]=min(free)
        remaining.remove(node)
    return colors


def plan(lib,geometry,mode):
    parents,near,true,seen,repeated=geometry
    phases={'slow2':2,'slow3':3}.get(mode,1)
    rounds=6
    fixed=color(true if mode=='planned' else repeated) if mode in ('planned','repeat') else None
    if mode=='split':
        fixed=color(true)
        if len(fixed)<len(parents):
            # The ninth color is the odd half of position 8 (index 15).
            # Only the two groups sharing that position slow down.
            phases=2
            fixed={i:(15 if a==8 else a) for i,a in color(true,9).items()}
    access={0:0}
    edges={}
    occupied=1
    lanes=0
    busy=Counter()
    rejected=Counter()
    for child,parent in enumerate(parents[1:],1):
        if parent not in access:
            rejected['upstream']+=1
            continue
        # Optional spatial reuse requires a complete view of the interference
        # neighborhood. Unknown geometry falls back to a single shared area.
        conflict={'survey':true,'one-hop':near,'missing':seen}.get(mode)
        denied=0
        for other,seat in access.items():
            if conflict is None or other in conflict[child]:
                denied |= 1<<seat
        if fixed is not None:
            denied=(1<<(8*phases))-1
            if child in fixed:
                denied^=1<<fixed[child]
        blocked=lanes
        if mode=='four':
            # At most one assignment per frequency lane. Neighbors of a
            # single radio must still exchange in different rounds.
            for slot in range(24):
                if lanes & (1<<slot):
                    for r in range(rounds):
                        blocked|=1<<(4*r+slot%4)
        for r in range(rounds):
            if busy[parent] & (1<<r):
                blocked|=15<<(4*r)
        selection=lib.lc_choose(denied,occupied,blocked,rounds,phases)
        if selection<0:
            rejected['access' if selection==-1 else 'link']+=1
            continue
        seat,slot=selection&255,selection>>8
        assert seat<8*phases and not denied&(1<<seat)
        assert slot<4*rounds and not blocked&(1<<slot)
        occupied|=1<<seat
        lanes|=1<<slot
        busy[parent]|=1<<(slot//4)
        busy[child]|=1<<(slot//4)
        access[child]=seat
        edges[child]=(parent,slot)
    conflicts=sum(i>j and j in true[i] and access[i]==access[j] for i in access for j in access)
    assert len(edges)+1==len(access) and len(access)+sum(rejected.values())==len(parents)
    assert not conflicts or mode in ('missing','one-hop','repeat')
    assert max(v.bit_count() for v in busy.values())<=3
    slow=(sum(i in (7,15) for i in access.values()) if mode=='split' else len(access)) if phases>1 else 0
    return dict(slow=slow,admitted=len(access),conflicts=conflicts,access_full=rejected['access'],
                link_full=rejected['link'],upstream=rejected['upstream'],period_s=10*phases,
                rounds_used=len({s//4 for _,s in edges.values()})),edges


class Replay:
    """One operator, one admission in flight, otherwise empty control turns."""
    def __init__(self,edges,seed,penalty):
        self.edges=edges
        self.clock=0
        self.air=0
        self.streams=defaultdict(dict)
        self.loss={}
        for child in sorted(edges):
            self.loss[child]=penalty+(12 if child%6==0 else 5)
            for u in (True,False):
                self.streams[child][u]=Random(seed*1000+2*child+int(u))

    def hop(self,child,up,size):
        # A grant contains both endpoint assignments. Time advances even
        # on a failed transmission. The link may spend one full pair per
        # attempt, including an explicit 48-byte link ACK in reverse.
        parent,slot=self.edges[child]
        start=(slot//4)*PAIR
        for _ in range(12):
            at=self.clock+(start-self.clock)%BEAT
            # Pre-admission management may choose the first direction of
            # the pair. Neither endpoint handles another link that round.
            self.clock=at+PAIR
            self.air+=rf(9,size)
            if 100*self.streams[child][up].random()<self.loss[child]:
                continue
            self.air+=rf(9,48)
            if 100*self.streams[child][not up].random()>=self.loss[child]:
                return True
        return False

    def join(self,child,flow):
        route=[]
        i=child
        while i:
            route.append(i)
            i=self.edges[i][0]
        # Timed from first authorized on-site contact. Include one local
        # discovery offer, followed by fresh proof even for prepared sites.
        if not self.hop(child,False,112):
            return False
        exchanges=[(True,96)]
        if flow=='field':
            exchanges.extend([(False,192),(True,72)])
        exchanges.extend([(False,112),(True,72)])
        for up,size in exchanges:
            for node in (route if up else reversed(route)):
                if not self.hop(node,up,size):
                    return False
        return True


def timings(edges,seed,flow,extra):
    sim=Replay(edges,seed,extra)
    times=[]
    for child in sorted(edges):
        start=sim.clock
        if not sim.join(child,flow):
            break
        times.append(sim.clock-start)
    return dict(done=len(times)==len(edges),total_s=sim.clock/S,air_s=sim.air/S,
                worst_s=max(times,default=0)/S)


def evaluate(lib,count):
    placements=defaultdict(Counter)
    installed=defaultdict(list)
    for seed in range(61305,61305+count):
        for shape in SHAPES:
            for n in SIZES:
                geometry=footprint(shape,n,seed)
                for mode in MODES:
                    row,edges=plan(lib,geometry,mode)
                    key=(shape,n,mode)
                    g=placements[key]
                    g['all']+=row['admitted']==n
                    g['clean']+=row['admitted']==n and row['conflicts']==0
                    g['unsafe']+=row['conflicts']>0
                    g['admitted']+=row['admitted']
                    g['minimum']=min(g.get('minimum',n),row['admitted'])
                    g['period_s']=max(g['period_s'],row['period_s'])
                    g['slow']+=row['slow']
                    g['slow_runs']+=row['slow']>0
                    g['max_slow']=max(g['max_slow'],row['slow'])
                    for reason in ('access_full','link_full','upstream'):
                        g[reason]+=row[reason]
                    if row['admitted']!=n or n not in (12,24):
                        continue
                    if mode!=('slow3' if shape=='dense' else 'planned'):
                        continue
                    for flow in ('field','prepared'):
                        for extra in (0,10):
                            installed[shape,n,mode,flow,extra].append(timings(edges,seed,flow,extra))
    return placements,installed


def summarize(placements,count):
    for (shape,n,mode),g in placements.items():
        yield dict(shape=shape,sites=n,mode=mode,period_s=g['period_s'],runs=count,
                   all_seated=g['all'],all_clear=g['clean'],any_conflict=g['unsafe'],
                   slow_runs=g['slow_runs'],slow_sites=g['slow'],max_slow=g['max_slow'],
                   min_sites=g['minimum'],mean_sites=round(g['admitted']/count,3),
                   access_denied=g['access_full'],link_denied=g['link_full'],upstream_missing=g['upstream'])


def times(installed,count):
    for (shape,n,mode,flow,extra),jobs in installed.items():
        ok=[r for r in jobs if r['done']]
        def p(k,q=50):
            return round(percentile([r[k] for r in ok],q),3) if ok else ''
        yield dict(shape=shape,sites=n,mode=mode,flow=flow,extra_loss=extra,
                   seeds=count,placed=len(jobs),complete=len(ok),median_s=p('total_s'),
                   p95_s=p('total_s',95),p95_slowest_node_s=p('worst_s',95),median_air_s=p('air_s'))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    cli.add_argument('--seeds',type=int,default=128)
    a=cli.parse_args()
    if not __debug__ or a.seeds<1:
        cli.error('Enable assertions and use positive seed count')
    for mode in ('us','mediumfast'):
        for center in ((8000,) if mode=='us' else (8000,8400)):
            mask_check(mode,center)
    with TemporaryDirectory() as d:
        lib=host(d)
        print('Join state',lib.lc_join_size(),'bytes')
        placements,installed=evaluate(lib,a.seeds)
    a.output.mkdir()
    save(a.output/'placement.csv',summarize(placements,a.seeds))
    save(a.output/'install.csv',times(installed,a.seeds))


if __name__=='__main__':
    main()
