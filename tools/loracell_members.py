#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Data CC BY 4.0.
"""Offline tower Wi-Fi expansion and subscription to an operator-local legacy service."""
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json

import loracell_buildings as buildings
import loracell_compat as compat
import loracell_twin as twin
from loracell_config import require, book
from loracell_config_binary import export
from loracell_core_sync import save
from loracell_discovery import ROOT, read, simulate
from loracell_auto import footprint, plan, color, host


def station(doc, anchor, node, mode, *, authorized=False, pps=False):
    """Propose one new radio at an existing, authenticated local AP."""
    require(authorized and pps and mode in ('access','backhaul'),'Missing authorization, role or PPS')
    raw,plans=twin.compile_plan(doc)
    index={n.name:n for n in plans[doc['plan']]}
    ap=index[anchor]
    require(ap.one('mode')=='access-point' and 'access' in ap.args,'Need local serving AP')
    require(type(node) is int and 1<=node<=65535 and all(n.node!=node for n in index.values()),
            'Invalid or used node ID')
    result=deepcopy(doc)
    result['plan']='tower'
    devices=result['nodes']
    name=f'{mode}-{node}'
    require(name not in devices,'Name in use')
    rf=[]
    if mode=='access':
        used={int(n.args['access'][-1]) for n in index.values() if 'access' in n.args}
        # Keep the starter profile's first 24 center positions unchanged.
        # Three more positions for each optional cell fit in the 31-center mask.
        free=sorted({6,7}-used)
        require(free,'No spare local access position')
        taken={int(n.args['access'][1]) for n in index.values() if n.home==ap.home and 'access' in n.args}
        cell=next(i for i in range(1,256) if i not in taken)
        rf.append(f'access cell {cell} profile sr channel-slot {free[0]}')
    else:
        require(ap.links,'No shared links to move')
        active=devices[anchor]['interfaces']['lora0']
        rf=[cmd for cmd in active if cmd.startswith('backhaul ')]
        for cmd in rf:
            active.remove(cmd)
        for other,slot,count in ap.links:
            peer=next(n for n in index.values() if n.node==other)
            cmds=devices[peer.name]['interfaces']['lora0']
            old=f'backhaul neighbor {ap.node} channel-slot {slot} pairs {count}'
            cmds[cmds.index(old)]=f'backhaul neighbor {node} channel-slot {slot} pairs {count}'
    devices[name]=dict(node=node,site=ap.site,home=devices[anchor]['home'],pps=True,
                       features=['loracell','tower-wifi'],router=[],
                       interfaces={'tower-wifi':['mode station',f'profile site-{ap.site}','no shutdown'],
                                   'lora0':rf+['no shutdown']})
    twin.compile_plan(result)
    return result


def extra_seats(lib):
    # Installed access colors remain pinned. Another access radio at the
    # anchor must also avoid that anchor's entire two-hop neighborhood.
    for n in (12,16,24):
        counts=defaultdict(int)
        for seed in range(61305,61561):
            geo=footprint('towns',n,seed)
            primary,_=plan(lib,geo,'planned')
            if primary['admitted']!=n:
                continue
            fixed=color(geo[2])
            free=8-len({fixed[i] for i in geo[2][0]|{0}})
            counts['ready']+=1
            counts['extra']+=free>=1
            counts['two']+=free>=2
        yield dict(sites=n,trials=256,planned=counts['ready'],
                   room_one_more_cell=counts['extra'],room_two_more_cells=counts['two'])


@dataclass(frozen=True)
class Member:
    node: int
    site: str
    home: str
    protocol: str
    preset: str
    channel: str   # Opaque reference to the approved service, never the key.
    epoch: int
    zone: str      # Verified legacy RF footprint. Unknown stays listen-only.
    verified: bool
    current: bool


@lru_cache(None)
def profiles():
    # Only import the fixed channel profile. Never inherit a gateway's
    # application contacts, native group privileges, secrets or trust.
    return {n.args['legacy'][0]:tuple(n.args['legacy'][2::2]) for n in book()[1]['gateways']
            if 'gateway' in n.features}


def member(doc,anchor,node,protocol,zone,*,verified=False):
    # The authenticated tower LAN supplies the site. The domain authority
    # supplies a current approved service. Neither comes from a radio name.
    require(protocol in profiles(),'No signed profile for this mode')
    d=doc['nodes'][anchor]
    require('mode access-point' in d['interfaces'].get('tower-wifi',[]),'No local AP')
    require(type(node) is int and 0<node<=65535 and
            all(v['node']!=node for v in doc['nodes'].values()),'Duplicate or invalid board')
    preset,channel=profiles()[protocol]
    return Member(node,anchor,d['home'],protocol,preset,channel,1,zone,verified,True)


def with_ap(doc,name):
    """Plan a local AP for a building tower that had no other boards."""
    result=deepcopy(doc)
    d=result['nodes'][name]
    require('tower-wifi' not in d['features'],'Occupied LAN')
    d['features'].append('tower-wifi')
    d['interfaces']={'tower-wifi':['mode access-point',f"profile site-{d['site']}",'no shutdown'],
                     **d['interfaces']}
    twin.compile_plan(result)
    return result


def membership(members,net,protocol,epoch=1,*,heard=()):
    """Issuer view. Re-evaluate on authenticated attachment, loss or policy change."""
    preset,channel=profiles()[protocol]
    root=net.root
    attached={root}|set(net.parent)
    require(len({m.node for m in members})==len(members),'Repeated board')
    eligible=[m for m in members if m.verified and m.current and m.site in attached and
              m.home==net.home and m.epoch==epoch and m.protocol==protocol and
              m.preset==preset and m.channel==channel]
    # An authenticated spectrum survey supplies the footprint references.
    # Common original RF events can merge footprints, never establish
    # isolation by silence. A contact number or display name is insufficient.
    known={m.node:m for m in eligible if m.zone}
    groups={k:{k} for k in known}
    events=defaultdict(set)
    for node,event in heard:
        if node in known:
            events[event].add(node)
    def merge(nodes):
        group=set().union(*(groups[n] for n in nodes))
        for n in group:
            groups[n]=group
    by_zone=defaultdict(set)
    for node,m in known.items():
        by_zone[m.zone].add(node)
    for nodes in (*by_zone.values(),*events.values()):
        merge(nodes)
    # Membership is ordered by admission. A lower numeric ID cannot
    # preempt an owner. Retire an old lease before enabling its successor.
    owners={}
    for k,m in known.items():
        owners.setdefault(min(groups[k]),m)
    require(len({m.site for m in owners.values()})==len(owners),'Ambiguous local egress')
    active=sorted(m.node for m in owners.values()) if len(owners)>1 else []
    return dict(discovered=sorted(m.node for m in eligible),active=active,
                monitor=sorted(m.node for m in eligible if m.node not in active),
                sites=sorted(m.site for m in owners.values()) if active else [])


def installation(protocol):
    base,claims,paths=[read(ROOT/(k+'.json')) for k in ('ridge','expansion','paths')]
    # This is an alternative to the native application gateway. No automatic
    # translation or simultaneous relay through the application gateway.
    del base['nodes']['ridge-mc']
    t,rows=simulate(base,claims,paths,61305,'staged')
    require(all(r['reason']=='complete' for r in rows),'Missing sites')
    d=with_ap(with_ap(t.net.desired,'office'),'hall')
    members=[member(d,site,node,protocol,site,verified=True)
             for site,node in [('ridge-local',130),('office',230),('hall',330)]]
    return t.net,d,members,paths


class GroupTunnel(compat.Trial):
    def __init__(self,mode,population,seed,paths):
        super().__init__(mode,population,'shared',seed,attempts=1)
        self.paths=paths

    def export(self,x,targets,p,ack):
        require(p.dst==-1 and not ack,'Only the selected legacy group may cross')
        return super().export(x,targets,p,ack)

    def erased(self,s,cost):
        return buildings.Tunnel.erased(self,s,cost)


def group_trial(net,paths,members,protocol,seed):
    from dataclasses import replace
    joined=membership(members,net,protocol)
    sites=joined['sites']
    require(len(sites) in (2,3) and net.root in sites,'Expected matched service')
    population=tuple(n if name in sites else 0 for name,n in zip(buildings.NAMES,buildings.SEGMENT))+(0,)
    mode=profiles()[protocol][0]
    model=GroupTunnel(mode,population,seed,paths)
    edges=[edge for edge in buildings.topology(net) if population[edge[0]]]
    posts=[]
    for p in compat.workload(seed,population):
        # Hold the load on each local RF channel. No private messages
        # are configured to use this tunnel.
        if p.scope=='remote':
            users=compat.members(population,compat.site(p.src))
            p=replace(p,dst=users[(users.index(p.src)+1)%len(users)])
        posts.append(p)
    c=model.run(posts,buildings.turns(edges,1))
    require(not c['remote'] and not c['unbound'],'Unexpected service')
    return dict(protocol=protocol,gateways=len(sites),seed=seed,group_posts=c['group'],
                listener_opportunities=c['listeners'],heard10=c['heard10'],heard60=c['heard'],
                dm_exports=0,copies=c['hop_copies'],air_us=c['tunnel_us'])


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    a=cli.parse_args()
    if not __debug__:
        cli.error('Enable assertions')
    out=a.output
    out.mkdir()
    with TemporaryDirectory() as d:
        save(out/'expansion.csv',extra_seats(host(d)))
    net,doc,_,_=installation('meshcore')
    for generation,(node,mode) in enumerate(((102,'backhaul'),(103,'access')),6):
        doc=station(doc,net.root,node,mode,authorized=True,pps=True)
        raw,plans=twin.compile_plan(doc)
        folder=out/mode
        export(folder,raw,plans,generation=generation)
        for name,text in raw.items():
            (folder/(name+'.cfg')).write_text(text)
        (folder/'tower.plan').write_text(''.join(name+'.cfg\n' for name in raw))
    def trials():
        for protocol in ('meshcore','meshtastic'):
            n,d,members,paths=installation(protocol)
            directory=out/protocol
            directory.mkdir()
            (directory/'base.json').write_text(json.dumps(d,indent=2)+'\n')
            steps=[membership(members[:i],n,protocol) for i in (1,2,3)]
            merged=membership(members,n,protocol,heard=[(230,'event1'),(330,'event1')])
            (directory/'service.json').write_text(json.dumps(dict(
                review_only=True,mode=protocol,profile=profiles()[protocol],members=[vars(m) for m in members],
                history=steps,overlap=merged),indent=2)+'\n')
            for size in (2,3):
                for seed in range(61305,61321):
                    yield group_trial(n,paths,members[:size],protocol,seed)
    save(out/'groups.csv',trials())


if __name__=='__main__':
    main()
