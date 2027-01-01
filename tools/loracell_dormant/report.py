# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Check the matched replay and size the radio independently of simulated occupancy."""
from collections import defaultdict
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from loracell_memory import Core, K, INTERNAL_RESERVE, PSRAM, PSRAM_LIMIT
from loracell_core_store import bank, TAIL
from loracell_r2_report import capacity
from .run import jobs, SEEDS
from .native import build, library

LICENSE='CC BY 4.0, Jonathan Yantis'
ID='seed load members meter_total meter_mode meter_policy meter_placement meter_sink cap hold_us'.split()
MATCH='trace group_trace boards scored_hours all_planned regional_wanted samples alarm_n urgent_n'.split()
SUM=('all_planned all_verified all_delivered lag_all_proof60 regional_wanted hear10 hear60 hear3600 '
     'samples landed alarm_n alarm180 urgent_n urgent_verified offered received weak weak_received '
     'due60 due120 due180 access8 clipped no_seat c_assigned c_appointments c_accepted c_duplicates '
     'queue_admit queue_drop wifi_tries wifi_missed wifi_overflow').split()
MAX='c_largest queue_peak wifi_tx wifi_rx'.split()

def key(row):
    return tuple(row[name] for name in ID)

def expected(seeds,hold,historical=False):
    for s,l,m,c,cap,h,_ in jobs(None,seeds,hold,historical):
        settings=(c.total,c.mode,c.policy,c.placement,c.sink) if c else (416,'base','none','edge','district')
        yield tuple(map(str,(s,l,m,*settings,cap,h)))

def summarize(rows):
    observed={key(x):x for x in rows}
    seeds={int(x['seed']) for x in rows}
    assert len(rows)==len(observed) and seeds==set(SEEDS[:len(seeds)])
    hold=int(rows[0]['hold_us'])
    historical=any(x['cap']=='4608' for x in rows)
    assert hold in (0,500000) and set(observed)==set(expected(sorted(seeds),hold,historical))
    controls={key(x)[:3]:x for x in rows if x['meter_mode']=='base'}
    groups=defaultdict(list)
    for k,x in observed.items():
        control=controls[k[:3]]
        assert all(x[name]==control[name] for name in MATCH)
        assert (x['boards'],x['samples'],x['alarm_n'],x['license'])==('28','16640','384',LICENSE)
        n={name:int(x[name] or 0) for name in SUM+MAX}
        assert min(n.values())>=0 and n['queue_peak']<=192 and n['wifi_tx']<=5 and n['wifi_rx']<=6
        assert n['all_verified']<=n['all_delivered']<=n['all_planned']
        assert n['hear10']<=n['hear60']<=n['hear3600']<=n['regional_wanted']
        assert n['alarm180']<=n['alarm_n'] and n['landed']<=n['samples']
        assert n['c_largest']<=int(x['cap']) and n['c_assigned']+n['no_seat']==int(x['meter_total'])-416
        assert n['c_accepted']<=n['c_assigned'] and n['c_accepted']+n['c_duplicates']<=n['c_appointments']
        assert n['received']<=n['access8']<=n['offered']
        if x['meter_mode']=='sync':
            assert (n['access8'],int(x['dupe8']),int(x['wake8']))==(
                n['c_accepted'],n['c_duplicates'],n['c_appointments'])
        groups[k[1:]].append(n)
    for k,panel in sorted(groups.items()):
        out=dict(zip(ID[1:],k),runs=len(panel))
        out.update({name:sum(r[name] for r in panel) for name in SUM})
        out.update({name:max(r[name] for r in panel) for name in MAX})
        out['runs99']=sum(100*r['all_verified']>=99*r['all_planned'] for r in panel)
        out['worst_dm_pct']=round(min(100*r['all_verified']/r['all_planned'] for r in panel),4)
        for name,base in [('all_verified','all_planned'),('hear10','regional_wanted'),('hear60','regional_wanted'),
                          ('landed','samples'),('alarm180','alarm_n'),('received','offered'),
                          ('access8','offered'),('weak_received','weak')]:
            out[name+'_pct']=round(100*out[name]/out[base],4) if out[base] else ''
        yield dict(**out,license=LICENSE)

def budgets(lib,link=None,historical=True):
    base=capacity(5,pressure=32)
    assert base['passes']
    if link is not None:
        # Only reuse the existing conservative RAM budget for a compatible link.
        z=link['bounds']
        assert z['_iram_end']-z['_iram_start']<=base['iram']
        assert z['_heap_start']-z['_data_start']<=base['dram']
        assert 0x3fcf0000-z['_heap_start']+32*K>=base['span']
        assert link['image_bytes']<=0x140000 and max(link['frame_bytes'].values())<=512
        assert {'lc_turn_at','lc_accept','lc_map_reserve','lc_pack_limit'}<=link['controller_symbols'].keys()
        assert {'CONFIG_ESP_WIFI_STATIC_RX_BUFFER_NUM=6','CONFIG_ESP_WIFI_STATIC_TX_BUFFER_NUM=5',
                'CONFIG_SPIRAM_MODE_QUAD=y'}<=set(link['config'])
    old=Core().external()['home']
    assert old==2048*64
    for limit in ((2048,4608) if historical else (2048,)):
        arena=lib.lc_map_bytes(limit)
        assert arena==816+26*limit
        for sd in ((False,True) if historical else (False,)):
            # Replace the original RAM directory once. Keep active service,
            # queues, deduplication and every other R2 pool fully charged.
            lookup=80*K if sd else 128*64
            scratch=4*K
            alarm_tail=8*8*32
            external=base['psram_free']+old-lookup-arena-scratch-alarm_tail
            internal=base['internal_free']-512-int(sd)*K
            yield dict(role='radio+sd' if sd else 'radio',limit=limit,arena=arena,
                       scratch=scratch,lookup=lookup,alarm_tail=alarm_tail,
                       free_internal=internal,free_psram=external,
                       internal_cushion=internal-INTERNAL_RESERVE,external_cushion=external-(PSRAM-PSRAM_LIMIT),
                       passes=int(internal>=INTERNAL_RESERVE and external>=PSRAM-PSRAM_LIMIT),
                       free_plus_1k=internal-K,free_plus_2k=internal-2*K,
                       pass_plus_1k=int(internal-K>=INTERNAL_RESERVE and external>=PSRAM-PSRAM_LIMIT),
                       pass_plus_2k=int(internal-2*K>=INTERNAL_RESERVE and external>=PSRAM-PSRAM_LIMIT),
                       directory_sd_20000=2*(bank(20000)+TAIL),directory_sd_32767=2*(bank(32767)+TAIL),
                       link_checked=int(link is not None),license=LICENSE)

def write(path,rows):
    data=list(rows)
    with path.open('x') as f:
        w=csv.DictWriter(f,data[0].keys(),lineterminator='\n')
        w.writeheader()
        w.writerows(data)

def report(folder):
    with (folder/'runs.csv').open() as f:
        rows=list(summarize(list(csv.DictReader(f))))
    probe=folder/'link.json'
    with TemporaryDirectory() as t:
        memory=list(budgets(library(build(t)),json.loads(probe.read_text()) if probe.exists() else None,
                            historical=any(x['cap']=='4608' for x in rows)))
    write(folder/'summary.csv',rows)
    write(folder/'memory.csv',memory)

if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=2:raise SystemExit('Run with assertions and one output directory')
    report(Path(sys.argv[1]))
