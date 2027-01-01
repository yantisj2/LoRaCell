#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Compile application binaries in a disposable workspace. No USB operations."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
PAIR=Path('firmware/pair')


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check_idle_owners(link_map):
    """The kernel idle thread must never resolve to a bench helper."""
    for symbol, owner in [('idle','kernel/libkernel.a(idle.c.obj)'),
                          ('pair_idle','app/libapp.a(main.c.obj)')]:
        entries=re.findall(r'^ +\.text\.'+symbol+r'\s+(0x[0-9a-f]+)\s+0x[0-9a-f]+\s+(\S+)',
                           link_map,re.MULTILINE)
        linked=[obj for addr,obj in entries if int(addr,16)]
        if len(linked)!=1 or not linked[0].endswith(owner):
            raise ValueError(f'unexpected T096 {symbol} owner: {linked}')


def build(board, destination):
    selected=[PAIR/x for x in ('pair.c','pair.h','plan.c','shadow.h','follower.h','busy.inc','diagnostic.h','field.h',
                               'vendor/monocypher.c','vendor/monocypher.h')]
    selected+=sorted(p.relative_to(ROOT) for p in (ROOT/PAIR/board).rglob('*')
                     if p.is_file() and (p.name in ('sdkconfig.defaults','t096_r2_defconfig',
                        'Kconfig.t096_r2','CMakeLists.txt','prj.conf','main.c','board.yml','t096_r2.dts',
                        'lamps.c','lamps.h','tft.c','recovery.c','recovery.h','app.h','board.c','dc_platform.c','console.c',
                        'usb_reference_interface.c','usb_ep0_recovery.cmake','usb-cdc-recovery.cmake',
                        'usb-ep0-recovery.json','usb-ep0-recovery.patch','usb-dma-health.json',
                        'usb-dma-health.patch','usb-cdc-recovery.json','usb-cdc-recovery.patch',
                        'usb_ep0_recovery.py','usb_cdc_recovery.py')))
    selected+=[Path('firmware/htv4/main')/name for name in ('status.h','status.c')]
    if board=='htv4':
        selected.append(Path('firmware/htv4/main/render.c'))
    selected.append(Path('tools/loracell_r2/dormant.h'))
    destination.mkdir(mode=0o700,parents=True,exist_ok=False)
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',IDF_COMPONENT_MANAGER='0',IDF_CCACHE_ENABLE='0')
    for key in ('SDKCONFIG','SDKCONFIG_DEFAULTS','EXTRA_COMPONENT_DIRS','PYTHONPATH',
                'CFLAGS','CXXFLAGS','EXTRA_CONF_FILE','DTC_OVERLAY_FILE','ZEPHYR_EXTRA_MODULES'):
        env.pop(key,None)
    with tempfile.TemporaryDirectory(prefix='lc-pair-') as tmp:
        tmp=Path(tmp)
        src=tmp/PAIR/board
        out=tmp/'build'
        for rel in selected:
            (tmp/rel).parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(ROOT/rel,tmp/rel)
        with (destination/'build.log').open('x') as log:
            def run(*cmd):
                subprocess.run(cmd,env=env,cwd=tmp,stdout=log,stderr=subprocess.STDOUT,check=True)
            if board=='htv4':
                idf=Path(env['IDF_PATH'])/'tools/idf.py'
                env['IDF_TARGET']='esp32s3'
                run(sys.executable,idf,'-C',src,'-B',out,'-DSDKCONFIG='+str(tmp/'sdkconfig'),'app')
                app=out/'loracell_htv4.bin'
                run(sys.executable,'-m','esptool','image_info',app)
                if app.stat().st_size>0x140000 or app.read_bytes()[0]!=0xe9:
                    raise ValueError('wrong image or app0 overflow')
            else:
                run('cmake','-S',src,'-B',out,'-GNinja','-DBOARD=t096_r2',
                    '-DPython3_EXECUTABLE='+sys.executable,
                    '-DZEPHYR_MODULES='+env['ZEPHYR_MODULES'],'-DUSER_CACHE_DIR='+str(tmp/'cache'))
                run('cmake','--build',out,'--parallel','6')
                check_idle_owners((out/'zephyr/zephyr.map').read_text())
                shutil.copyfile(out/'zephyr/.config',destination/'zephyr.config')
                config=(out/'zephyr/.config').read_text().splitlines()
                app=out/'zephyr/zephyr.bin'
                sp,reset=struct.unpack('<II',app.read_bytes()[:8])
                if ('CONFIG_FLASH_LOAD_OFFSET=0x26000' not in config or
                    'CONFIG_FLASH_LOAD_SIZE=0xaf000' not in config or
                    'CONFIG_SOC_EARLY_RESET_HOOK=y' not in config or
                    any(x in config for x in ['CONFIG_FLASH=y','CONFIG_BT=y','CONFIG_WATCHDOG=y','CONFIG_GPIO_AS_PINRESET=y']) or
                    not 0x20020000<sp<=0x20040000 or sp%8 or reset%2!=1 or
                    not 0x26000<reset<0x26000+app.stat().st_size<=0xd5000):
                    raise ValueError('application bounds or profile mismatch')
        sha=digest(app)
        shutil.copyfile(app,destination/'app.bin')
        if sha!=digest(destination/'app.bin'):
            raise IOError('artifact digest mismatch')
        meta=dict(target=board,sha256=sha,size=app.stat().st_size,
                  sources={str(p):digest(tmp/p) for p in selected})
        if board=='t096':
            # The source tag distinguishes bench builds on a shared USB VID/PID.
            tags=set(re.findall(rb'[0-9a-f]{64}\x00',app.read_bytes()))
            if len(tags)!=1:
                raise ValueError('missing or ambiguous T096 source ID')
            meta['startup_id']=tags.pop()[:16].decode('ascii')
        (destination/'build.json').write_text(json.dumps(meta,indent=2)+'\n')
        print(board,meta['size'],sha)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('board',choices=['t096','htv4'])
    p.add_argument('destination',type=Path)
    args=p.parse_args()
    build(args.board,args.destination.resolve())
