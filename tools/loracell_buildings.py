#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Measurements CC BY 4.0.
"""Optional, explicitly approved MeshCore tunnel over the two discovered building links."""
import argparse
from pathlib import Path

import loracell_compat as compat
from loracell_config import require
from loracell_core_sync import save
from loracell_discovery import ROOT, read, simulate, QUANTUM, BEAT

# Keep 1 as the fork. Existing label routes between 0, 1 and 2 use just
# 0--1 and 1--2, including when the (absent) model edge 0--3 is cut.
NAMES=('office','ridge-local','hall')
SEGMENT=(8,24,8,0)


def topology(net):
    require(all(net.parent.get(n)==net.root==NAMES[1] for n in ('office','hall')),
            'Both direct building links required')
    for a in range(3):
        for b in range(3):
            for detour in (False,True):
                path=compat.path(a,b,detour)
                require(all(abs(x-y)==1 and max(x,y)<3 for x,y in zip(path,path[1:])),
                        'Tunnel must stay on the discovered paths')
    return [(i,1) for i in (0,2)]


def turns(edges,pairs):
    # Separate sensitivity calculation AFTER commissioning. Reserve one
    # bidirectional exchange per building, or test an operator upgrade to two.
    require(pairs in (1,2),'Invalid turn count')
    for beat in range(compat.FIRST,compat.STOP,BEAT*compat.S):
        for k in range(pairs):
            start=beat+(3+5*k)*compat.S
            for j,(a,b) in enumerate(edges):
                for direction,(x,y) in enumerate(((a,b),(b,a))):
                    yield compat.Slot(start+(2*j+direction)*QUANTUM,x,y,0,False)


class Tunnel(compat.Trial):
    def __init__(self,seed,paths):
        super().__init__('us',SEGMENT,'shared',seed,attempts=1)
        self.paths=paths

    def erased(self,s,cost):
        child=s.dst if s.src==1 else s.src
        loss=self.paths[NAMES[child]][NAMES[1]][int(s.dst==1)]
        return self.core.random()*100<loss


def trial(seed,edges,pairs,paths):
    posts=compat.workload(seed,SEGMENT)
    m=Tunnel(seed,paths)
    c=m.run(posts,turns(edges,pairs))
    require(all({x,y} in ({0,1},{1,2}) for _,_,x,y in m.sent_once),'Unexpected path')
    return dict(seed=seed,pairs=pairs,**{k:c[k] for k in (
        'remote','remote_got','remote_verified','before_timer','listeners','heard10','heard',
        'hop_copies','unbound','expired','link_lost','tunnel_us','legacy_us')})


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    cli.add_argument('--fixtures',type=Path,default=ROOT)
    args=cli.parse_args()
    if not __debug__:
        cli.error('Enable assertions')
    base,claims,paths=[read(args.fixtures/(k+'.json')) for k in ('ridge','expansion','paths')]
    discovery,rows=simulate(base,claims,paths,61305,'staged')
    require(all(r['reason']=='complete' for r in rows),'Unconfirmed topology')
    edges=topology(discovery.net)
    save(args.output,(trial(seed,edges,pairs,paths) for seed in range(61305,61321) for pairs in (1,2)))


if __name__=='__main__':
    main()
