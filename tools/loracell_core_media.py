#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original tables CC BY 4.0.
"""SD policy and synthetic directory loads. Does not access devices."""
from collections import OrderedDict
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import argparse
import json

import loracell_core_store as db
from loracell_core_sync import Mirror, save, percentile, S, SEEDS, LAN, r2
from loracell_config import FLASH_LIMIT


def media_ok(limit, storage, verified=True, present=True, current=True):
    return (0<limit<=32767 and present and verified and current and
            (storage=='sd' or (storage=='flash' and limit<=FLASH_LIMIT)))


def sizing():
    for n in (352,1024,1025,2048,4096,8192,16384,32767):
        media = 'flash' if n<=FLASH_LIMIT else 'sd'
        assert media_ok(n,media)
        for board in ('radio','ip-only'):
            radio = board=='radio'
            flash = db.CONFIG+db.FENCE+radio*db.ROSTER
            registry = 2*(db.bank(n)+db.TAIL)
            flash += registry if media=='flash' else 0
            # For SD use a fixed 16-bit ID -> slot index, two 4 KiB pages
            # and 128 warm 64-byte handles. Never load all records in RAM.
            pool = 64*n+8*db.K if media=='flash' else 65536+16*db.K
            free = db.R2['psram_free']+2048*64-pool if radio else ''
            yield dict(limit=n,media=media,board=board,state_flash=flash,
                       registry_sd=registry if media=='sd' else 0,
                       flash_with_reserves=flash+db.BASE+db.SYSTEM['journal'],
                       lookup_psram=pool,before_driver_free_psram=free,
                       bank_pages=db.bank(n)//db.PAGE,
                       slot_limit=32767)


def restore(t,n,link):
    m=Mirror(t,link)
    m.snapshot(n,8)
    return m.end/S,m.stats['radio_us']/S


def lookup(lib,n,read_ms,hold_ms,case,seed):
    # A serialized independent site LAN for the isolated server. Two local
    # exchanges per proof check. No RF time or controller compute credit.
    rng=Random(seed)
    loss=Random(10000+seed)
    lan=r2.Wifi()
    assert lib.lc_wifi_init(lan,LAN,hold_ms*1000,5,6)
    cache=OrderedDict()
    end,miss,failed=0,0,0
    if case=='restart':
        jobs=[(0,i) for i in range(352)]
    elif case=='proof':
        jobs=[(j*S,rng.randrange(n)) for j in range(3600)]
    else:
        jobs=[(j*S//5,rng.randrange(n)) for j in range(18000)]
    waits=[]
    for ready,u in jobs:
        now=max(ready,end)
        # Queue is at the caller. No aggregate backlog allocated on R2.
        for direction in range(2):
            for _ in range(3):
                # Give the existing booking calendar time to release scarce buffers.
                done=lib.lc_reserve(lan,now,now,now+S)
                assert done
                now=done
                if loss.random()>=r2.tr.WIFI_LOSS:
                    break
            else:
                failed+=1
                break
            if direction==0:
                if u not in cache:
                    miss+=1
                    now+=read_ms*1000
                    if len(cache)==128:
                        cache.popitem(last=False)
                cache[u]=1
                cache.move_to_end(u)
        else:
            waits.append(now-ready)
        end=now
    assert len(waits)+failed==len(jobs) and not lan.overflow
    return dict(n=len(jobs),miss=miss,fail=failed,p95=percentile(waits)/S,
                in10=sum(d<=10*S for d in waits),finish=end/S,peak=lan.tx_peak)


def evaluate(source,dest):
    traces=[json.loads((source/f'{k}.json').read_text()) for k in SEEDS]
    save(dest/'media.csv',sizing())
    def timings():
        for n in (1024,1025,8192,32767):
            for link in ('wifi','23','01'):
                samples=[restore(t,n,link) for t in traces]
                yield dict(limit=n,link=link,runs=len(samples),
                           median_s=round(percentile([s for s,_ in samples],50),3),
                           worst_s=round(max(s for s,_ in samples),3),
                           mean_air_s=round(sum(a for _,a in samples)/len(samples),3))
    save(dest/'reseeds.csv',timings())
    with TemporaryDirectory() as tmp:
        lib=r2.library(r2.build(tmp))
        def panel():
            for case in ('proof','restart','every-message'):
                for read in (2,20,250):
                    for hold in (0,500):
                        runs=[lookup(lib,8192,read,hold,case,i) for i in SEEDS[:4]]
                        total=sum(r['n'] for r in runs)
                        yield dict(case=case,limit=8192,read_ms=read,hold_ms=hold,runs=len(runs),
                                   checks=total,miss=sum(r['miss'] for r in runs),
                                   failed=sum(r['fail'] for r in runs),in10=sum(r['in10'] for r in runs),
                                   worst_p95_s=round(max(r['p95'] for r in runs),3),
                                   worst_finish_s=round(max(r['finish'] for r in runs),3),
                                   peak=max(r['peak'] for r in runs))
        save(dest/'lookup.csv',panel())


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('traces',type=Path)
    cli.add_argument('output',type=Path)
    a=cli.parse_args()
    if not __debug__:
        cli.error('Enable assertions')
    a.output.mkdir()
    evaluate(a.traces,a.output)
