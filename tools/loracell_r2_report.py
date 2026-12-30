#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Check reference counts and calculate matched costs on the R2 outage sweep."""
import csv
from collections import Counter
import json
from pathlib import Path
import sys

import loracell_r2 as r
import loracell_memory as memory
import loracell_interregion as region

DOCS=r.ROOT/'docs'
K=1024
TAGS={'profile','home','level','seed','outcomes','resident_trace','license'}
RADIO={'tx_peak','rx_peak','waits','blocked'}


def capacity(tx,pressure=32):
    """Charge the controller within the existing total allowances, once."""
    if tx not in (4,5) or pressure<0:
        raise ValueError('invalid R2 profile')
    link=json.loads((DOCS/f'loracell-r2-link-{tx}.json').read_text())
    flags=set(link['config'])
    assert {'CONFIG_SPIRAM_MODE_QUAD=y','CONFIG_ESP_WIFI_STATIC_RX_BUFFER_NUM=6',
            f'CONFIG_ESP_WIFI_STATIC_TX_BUFFER_NUM={tx}','CONFIG_ESP32S3_DATA_CACHE_SIZE=0x8000',
            'CONFIG_ESP32S3_INSTRUCTION_CACHE_SIZE=0x4000','CONFIG_ESP32S3_TRACEMEM_RESERVE_DRAM=0x0'}<=flags
    bounds=link['bounds']
    iram=bounds['_iram_end']-bounds['_iram_start']
    dram=bounds['_heap_start']-bounds['_data_start']
    assert 0x3fc88000<=bounds['_data_start']<=bounds['_heap_start']<0x3fcf0000
    # Internal byte-addressable span after boot in the IDF 5.5.5 S3 layout.
    # Gross ceiling only. No allocation, fragmentation or hardware credit.
    span=0x3fcf0000-bounds['_heap_start']+32*K
    core=memory.Core(networks=512,padding=16,runtime_kib=pressure)
    static=core.internal()
    internal=dict(static,iram=max(iram,static['iram']),static_dram=max(dram,static['static_dram']),
                  wifi_ip=(40+2*(tx-4))*K,diagnostics=4*K)
    external=dict(core.external(),outgoing=r.CAP*8*r.ct.sizeof(r.Record),
                  border=region.overhead(True),roaming=24*16*96,more_proofs=256*96,cold_log=4*K)
    # 1 KiB per link after the two 8-frame windows. The queue header fits inside it.
    assert 8*(r.ct.sizeof(r.Queue)-r.CAP*96+16*256)<=external['link_windows']
    assert r.ct.sizeof(r.Wifi)+(6+tx)*1600 <= internal['wifi_ip']
    usable=min(memory.SRAM-sum(internal.values()),
               span-sum(v for k,v in internal.items() if k not in ('cache_system','iram','static_dram')))
    flash=sum(core.flash().values())+64*K
    return dict(tx=tx,iram=iram,dram=dram,span=span,app=link['image_bytes'],internal_free=usable,
                psram_free=memory.PSRAM-sum(external.values()),flash_free=memory.FLASH-flash,
                passes=(usable>=memory.INTERNAL_RESERVE and sum(external.values())<=memory.PSRAM_LIMIT
                        and flash<=memory.FLASH_LIMIT and link['image_bytes']<=0x140000))


def validate(rows):
    with (DOCS/'loracell-controller-model.csv').open() as f:
        original={(x['home'],x['level'],x['seed']):x for x in csv.DictReader(f)
                  if x['scenario']=='repair' and x['policy']=='mask' and x['plan']=='guard10'}
    index={}
    for x in rows:
        key=(x['home'],x['level'],x['seed'],x['profile'])
        assert key not in index and x['license']==r.sim.op.LICENSE,key
        index[key]=x
    expected={(h,l,str(s),p) for h in r.sim.CASES for l in ('plus','ten') for s in r.SEEDS for p in r.PROFILES}
    assert set(index)==expected,sorted(set(index)^expected)[:4]
    for (h,l,s,p),x in index.items():
        base=index[h,l,s,'python']
        if p=='python':
            prev=original[h,l,s]
            assert all(x[k]==prev[k] for k in x.keys()&prev.keys() if prev[k]),(h,l,s)
        assert x['resident_trace']==base['resident_trace']
        assert all(x[k]==base[k] for k in ('resident_planned','weak_n','cut_planned','cut_weak_planned',
                                           'cut_alarms','cut_weak_alarms','listeners','samples'))
        counts={k:int(v) for k,v in x.items() if k not in TAGS}
        assert min(counts.values())>=0
        assert counts['peak_queue']<=(256 if p=='python' else r.CAP)
        assert counts['cut_weak_verified']<=counts['cut_weak_planned']<=counts['cut_planned']
        assert counts['cut_weak_proof180']<=counts['cut_weak_verified']<=counts['cut_verified']
        if p in ('r2','retained','stalled','wide500','tx5-500'):
            assert {k for k in x if x[k]!=base[k]}<=RADIO|{'profile'},(h,l,s,p)
    return index


def summarize(index,level,profile):
    rows=[x for (h,l,s,p),x in index.items() if l==level and p==profile]
    ref='wide500' if profile in ('r2-500','tx5-500') else 'python'
    pairs=[(x,index[x['home'],level,x['seed'],ref]) for x in rows]
    total=Counter()
    for x in rows:
        total.update({k:int(v) for k,v in x.items() if k not in TAGS})
    out=dict(level=level,profile=profile,reference=ref,runs=len(rows),
             identical=sum(x['outcomes']==b['outcomes'] for x,b in pairs),
             runs99=sum(100*int(x['resident_verified'])>=99*int(x['resident_planned']) for x in rows))
    for k in ('peak_queue','tx_peak','rx_peak'):
        out[k]=max(int(x[k]) for x in rows)
    for k in ('resident_planned resident_verified cut_planned cut_verified cut_proof180 cut_weak_planned '
              'cut_weak_verified cut_weak_proof180 cut_alarms cut_alarm_ok cut_weak_alarms cut_weak_alarm_ok '
              'weak_n weak_confirmed weak_alerts weak_alert_ok bus_requests bus_retries waits blocked '
              'bus_missed failed_tx fresh_frames rf_tx retry').split():
        out[k]=total[k]
    out['drops']=sum(total[k+'_drop'] for k in r.tr.NAMES)
    for k in ('resident_verified','weak_confirmed','weak_alert_ok','cut_verified','cut_weak_verified'):
        out[k+'_delta']=sum(int(x[k])-int(b[k]) for x,b in pairs)
    return dict(**out,license=r.sim.op.LICENSE)


def report(source,target):
    index=validate(csv.DictReader(source))
    out=None
    for level in ('plus','ten'):
        for p in r.PROFILES:
            row=summarize(index,level,p)
            if out is None:
                out=csv.DictWriter(target,list(row),lineterminator='\n')
                out.writeheader()
            out.writerow(row)


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    with (DOCS/'loracell-r2-seeds.csv').open() as f:
        report(f,sys.stdout)
    for tx in (4,5):
        print(capacity(tx),file=sys.stderr)
