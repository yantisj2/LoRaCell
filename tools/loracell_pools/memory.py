# Copyright (c) 2026 Jonathan Yantis. MIT. Derived data CC BY 4.0.
"""Size the enabled pools. Charge only demonstrated, whole-KiB linker gains."""
import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .board import (ALL, ACCESS, METERS, ROAM, BORDER, links, build, library, Pools,
                    BASE, FIXED_INTERNAL, FIXED_EXTERNAL, INTERNAL_RESERVE, PSRAM_LIMIT,
                    SRAM, PSRAM, K)

PROFILES = {
    'access': ACCESS,
    'access-meters': ACCESS|METERS,
    'leaf': ACCESS|METERS|links(1),
    'relay': links(2),
    'district': ACCESS|METERS|links(7),
    'border': BORDER|links(8),
    'full': ALL,
}
LICENSE = 'CC BY 4.0, Jonathan Yantis'

def configs(folder):
    source = {mode:json.loads((folder/(mode+'.json')).read_text())
              for mode in ('both','general','rx','flash')}
    ref = source['both']
    fixed = {k for k in ref['config'] if 'IRAM_OPT' not in k}
    assert {'CONFIG_ESP_WIFI_STATIC_RX_BUFFER_NUM=6','CONFIG_ESP_WIFI_STATIC_TX_BUFFER_NUM=5',
            'CONFIG_SPIRAM_MODE_QUAD=y'} <= fixed
    assert ref['bounds']['_heap_start']==0x3fcf0000+32*K-BASE['span']
    for mode,z in source.items():
        assert all(z[k]==ref[k] for k in ['idf','toolchain'])
        assert {k for k in z['config'] if 'IRAM_OPT' not in k}==fixed
        for label,key in [('general','ESP_WIFI_IRAM_OPT'),('rx','ESP_WIFI_RX_IRAM_OPT')]:
            assert ('CONFIG_'+key+'=y' if mode in ('both',label) else '# CONFIG_'+key+' is not set') in z['config']
        assert {'lc_apply','lc_pool_bytes','lc_accept','lc_pack_limit','lc_reserve'}<=z['controller_symbols'].keys()
        assert z['image_bytes']<=0x140000 and max(z['frame_bytes'].values())<=256
        bounds=z['bounds']
        assert bounds['_iram_start']==ref['bounds']['_iram_start']
        assert bounds['_heap_start']-bounds['_data_start']<=BASE['dram']
        delta=ref['bounds']['_heap_start']-bounds['_heap_start']
        iram=ref['bounds']['_iram_end']-bounds['_iram_end']
        left=z['sections']['diram_remain']-ref['sections']['diram_remain']
        # These describe overlapping memory. Do not add the three differences.
        credit=min(iram,delta,left,16*K)//K*K
        yield dict(mode=mode,heap_shift=delta,iram_saved=iram,diram_delta=left,
                   credited=credit,link_bytes=z['image_bytes'],
                   internal_free=SRAM-FIXED_INTERNAL+credit,
                   change_vs_previous=credit-512,above_floor=SRAM-FIXED_INTERNAL+credit-INTERNAL_RESERVE,
                   idf=z['idf'],toolchain=z['toolchain'],license=LICENSE)

def roles(lib):
    p=Pools()
    for role,mask in PROFILES.items():
        assert lib.lc_apply(p,mask,0,FIXED_INTERNAL,FIXED_EXTERNAL)
        assert sum(bool(addr) for addr in p.slot)==mask.bit_count()
        charge=lib.lc_pool_bytes(mask)
        assert FIXED_EXTERNAL+charge<=PSRAM_LIMIT
        yield dict(role=role,mask=mask,links=(mask>>4).bit_count(),
                   pool_bytes=charge,psram_free=PSRAM-FIXED_EXTERNAL-charge,
                   saved_vs_full=lib.lc_pool_bytes(ALL)-charge,license=LICENSE)
        assert lib.lc_apply(p,0,mask,FIXED_INTERNAL,FIXED_EXTERNAL)
        assert not any(p.slot)

def write(path,rows):
    data=list(rows)
    with path.open('x') as f:
        w=csv.DictWriter(f,data[0],lineterminator='\n')
        w.writeheader()
        w.writerows(data)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--links',type=Path,help='directory containing four ESP-IDF JSON reports')
    args=parser.parse_args()
    if not __debug__: parser.error('Enable assertions')
    args.output.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as tmp:
        write(args.output/'roles.csv',roles(library(build(tmp))))
    if args.links:
        write(args.output/'memory.csv',configs(args.links))
