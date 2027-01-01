# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Host bindings and reservation accounting for the R2 feature pools."""
import ctypes as ct
from pathlib import Path
import subprocess

from loracell_dormant import native
from loracell_memory import Core, K, SRAM, PSRAM, PSRAM_LIMIT, INTERNAL_RESERVE
from loracell_r2_report import capacity, region

ACCESS, METERS, ROAM, BORDER, LINK = 1, 2, 4, 8, 16
ALL = 4095
MAX_METERS = 2048
POOL_OVERHEAD = 512  # Reserve for heap metadata across up to twelve PSRAM allocations.
MANAGER = 512        # Internal control block and extra stack contingency.
BASE = capacity(5, pressure=32)
FIXED_INTERNAL = SRAM - BASE['internal_free'] + 512 + MANAGER
MODEL = Core(networks=512, padding=16, runtime_kib=32).external()
LINK_BYTES = 192*96 + MODEL['link_windows']//8 + 8*32
ACCESS_BYTES = MODEL['serving'] + 128*64
ROAM_BYTES = MODEL['visitors'] + 24*16*96
BORDER_BYTES = MODEL['peer_policy'] + region.overhead(True) - region.overhead(False)
# Keep a default regional route, resident queues and duplicate caches on every board.
FIXED_EXTERNAL = (PSRAM - BASE['psram_free'] - MODEL['home'] - MODEL['serving']
                  - 8*(LINK_BYTES-8*32) - ROAM_BYTES - BORDER_BYTES + POOL_OVERHEAD)

class Pools(ct.Structure):
    _fields_=[('slot',ct.c_void_p*12),('enabled',ct.c_uint)]

def build(folder,cc='cc'):
    path=Path(folder)/'pools.so'
    subprocess.run([cc,'-std=c11','-Os','-shared','-fPIC','-Wall','-Wextra','-Werror',
                    *(str(native.SRC/f) for f in ('regional.c','dormant.c','pools.c')),
                    '-o',str(path)],check=True)
    return path

def library(path):
    lib=native.library(path)
    lib.lc_pool_bytes.argtypes=[ct.c_uint]
    lib.lc_pool_bytes.restype=ct.c_size_t
    lib.lc_apply.argtypes=[ct.POINTER(Pools),ct.c_uint,ct.c_uint,ct.c_size_t,ct.c_size_t]
    lib.lc_apply.restype=ct.c_int
    for bit,cost in [(ACCESS,ACCESS_BYTES),(ROAM,ROAM_BYTES),(LINK,LINK_BYTES),
                     (METERS,lib.lc_map_bytes(MAX_METERS)+4096),(BORDER,BORDER_BYTES)]:
        assert lib.lc_pool_bytes(bit)==cost
    assert PSRAM-FIXED_EXTERNAL-lib.lc_pool_bytes(ALL)==936056-POOL_OVERHEAD
    return lib

def links(n):
    if not 0<=n<=8:
        raise ValueError('At most eight neighbors on one board')
    return ((1<<n)-1)*LINK

def plan(nodes,assignments,visitors=()):
    """Apply the R2 deployment rules to a single simulator network."""
    from loracell_config import validate
    validate(nodes)
    if len({n.home for n in nodes})!=1:
        raise ValueError('Plan one network at a time')
    sd=[n for n in nodes if 'directory' in n.features]
    if {n.one('directory') for n in sd}!={'primary','standby'} or len(sd)!=2:
        raise ValueError('Two directory controllers required')
    for n in sd:
        if ('lora0.state' in n.args or 'tower-wifi' not in n.features or n.one('storage')!='sd'):
            raise ValueError('Use separate Wi-Fi SD controllers')
    radio={n.node:n for n in nodes if 'lora0.state' in n.args}
    access={k for k,n in radio.items() if 'access' in n.args}
    if (set(assignments)-access or set(visitors)-access or
        any(type(n) is not int or not 0<=n<=MAX_METERS for n in assignments.values())):
        raise ValueError('Invalid access roster or visitor role')
    if sum(assignments.values())>int(sd[0].one('client-limit')):
        raise ValueError('Directory capacity exceeded')
    return {k:(links(len(n.links)) | (ACCESS if k in access else 0)
               | (ROAM if k in visitors else 0) | (METERS if assignments.get(k) else 0)
               | (BORDER if 'peering' in n.features else 0)) for k,n in radio.items()}
