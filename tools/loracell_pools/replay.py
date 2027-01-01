# Copyright (c) 2026 Jonathan Yantis. MIT. Derived data CC BY 4.0.
"""Compare fixed and role-based pools. Vary Wi-Fi service time independently of link flags."""
import argparse
from contextlib import contextmanager
import csv
import ctypes as ct
from multiprocessing import Pool
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import loracell_outage as outage
from loracell_dormant import native, mixed
from loracell_dormant.run import SEEDS, PROTECT, STEADY
from .board import (Pools, build, library, ACCESS, METERS, MAX_METERS, ALL, links,
                    FIXED_INTERNAL, FIXED_EXTERNAL)

R=native.r
CASES=('steady104','steady24','batch104','medium104','home3','home4')
# These are test inputs. No implied map from ESP-IDF flags to service time.
ARMS=(('fixed',3000),('roles',3000),('roles',3500),('roles',4500),('roles',6000),('roles',10000))

@contextmanager
def provision(lib,cls,enabled,meters,stats):
    """Bind one serving controller per site, conservatively charging all of its links."""
    if not enabled:
        yield
        return
    original=cls.__init__
    boards={}
    def allocate(m,i,size):
        addr=boards[i].slot[1]
        assert m.limit==MAX_METERS and addr
        return (ct.c_char*size).from_address(addr),(ct.c_char*4096).from_address(addr+size)

    def attach(router,model):
        original(router,model)
        assert not boards
        for site in sorted({i for i,j in router.routes}):
            routes=[q for (i,j),q in sorted(router.routes.items()) if i==site]
            mask=ACCESS | links(len(routes)) | (METERS if meters else 0)
            state=boards[site]=Pools()
            assert lib.lc_apply(state,mask,0,FIXED_INTERNAL,FIXED_EXTERNAL)
            stats['max_links']=max(stats['max_links'],len(routes))
            stats['peak_bytes']=max(stats['peak_bytes'],lib.lc_pool_bytes(mask))
            for k,q in enumerate(routes):
                assert q.n==0
                q.pool=R.Queue.from_address(state.slot[4+k])
                assert not q.pool.used and q.pool.head[0]==255
        assert len(boards)==24
    with patch.object(cls,'__init__',attach),patch.object(native.Maps,'allocate',allocate):
        try:
            yield
        finally:
            # End of offline observation, after all counters were captured. Do
            # not mistake cleanup of a finished simulation for a live drain.
            for state in boards.values():
                for addr in state.slot[4:]:
                    if addr:
                        q=R.Queue.from_address(addr)
                        stats['end_queued']+=q.used
                        lib.lc_init(q)
                assert lib.lc_apply(state,0,ALL,FIXED_INTERNAL,FIXED_EXTERNAL)

def replay(job):
    path,case,seed,policy,duration=job
    lib=library(path)
    stats=dict(max_links=0,peak_bytes=0,end_queued=0)
    with patch.object(R.tr,'WIFI_US',duration):
        if case.startswith('home'):
            with provision(lib,R.Controller,policy=='roles',False,stats):
                row=outage.run((case,'plus',seed,'hybrid',path))
        else:
            members=24 if case=='steady24' else 104
            load='half' if case=='medium104' else 'plus'
            cfg=PROTECT if case=='batch104' else STEADY
            with native.controller(lib,MAX_METERS,500000),provision(
                    lib,native.b.Paced,policy=='roles',True,stats):
                row=mixed.run((seed,load,members,cfg))
    return dict(case=case,pools=policy,exchange_us=duration,**stats,**row)

def jobs(path,n):
    for policy,duration in ARMS:
        for s in SEEDS[:n]:
            for case in CASES:
                yield path,case,s,policy,duration

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('output',type=Path)
    ap.add_argument('--seeds',type=int,choices=range(1,len(SEEDS)+1),default=1)
    ap.add_argument('--jobs',type=int,default=4)
    a=ap.parse_args()
    if not __debug__ or a.jobs<1:
        ap.error('Enable assertions and set a positive worker count')
    a.output.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory() as d,Pool(a.jobs,maxtasksperchild=8) as workers:
        path=build(d)
        with (a.output/'mixed.csv').open('x') as mixed_out,(a.output/'outage.csv').open('x') as cut_out:
            writers={}
            for row in workers.imap_unordered(replay,jobs(path,a.seeds)):
                f=cut_out if row['case'].startswith('home') else mixed_out
                if f not in writers:
                    writers[f]=csv.DictWriter(f,row.keys(),lineterminator='\n')
                    writers[f].writeheader()
                writers[f].writerow(row)
                f.flush()

if __name__=='__main__':
    main()
