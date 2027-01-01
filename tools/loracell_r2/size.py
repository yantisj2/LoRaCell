#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Ephemeral ESP32-S3 link-size check. No firmware bundle is produced or installed."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def probe(tx,dormant=False,wifi="both",pools=False):
    dormant=dormant or pools
    sdk=Path(os.environ['IDF_PATH']).resolve()
    root=Path(__file__).resolve().parent
    env=dict(os.environ, IDF_COMPONENT_MANAGER='0',IDF_CCACHE_ENABLE='0',
             PYTHONDONTWRITEBYTECODE='1',IDF_TARGET='esp32s3')
    env.pop('SDKCONFIG_DEFAULTS',None)
    with tempfile.TemporaryDirectory(prefix='lc-r2-') as tmp:
        project=Path(tmp)/'probe'
        target=Path(tmp)/'out'
        shutil.copytree(root,project,ignore=shutil.ignore_patterns('build','sdkconfig','__pycache__'))
        defaults=project/'sdkconfig.defaults'
        key='CONFIG_ESP_WIFI_STATIC_TX_BUFFER_NUM='
        defaults.write_text(defaults.read_text().replace(key+'4',key+str(tx)))
        flags=[]
        if pools or wifi!='both':
            for mode,name in (('general','ESP_WIFI_IRAM_OPT'),('rx','ESP_WIFI_RX_IRAM_OPT')):
                flags.append(f'CONFIG_{name}=y' if wifi in ('both',mode) else f'# CONFIG_{name} is not set')
            with defaults.open('a') as f:
                f.write('\n'.join(flags)+'\n')
        cmd=[sys.executable,str(sdk/'tools/idf.py'),'-C',str(project),'-B',str(target),
             '-G','Ninja' if shutil.which('ninja') else 'Unix Makefiles','app']
        if dormant:
            cmd.insert(-1,'-DLC_DORMANT=ON')
        if pools:
            cmd.insert(-1,'-DLC_POOLS=ON')
        result=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        if result.returncode:
            print(result.stdout[-6000:],file=sys.stderr)
            result.check_returncode()
        elf=target/'r2_probe.elf'
        report=json.loads(subprocess.check_output([sys.executable,'-m','esp_idf_size','--format','json',
                          str(elf.with_suffix('.map'))],env=env))
        fields=('CONFIG_SPIRAM','CONFIG_ESP32S3_INSTRUCTION_CACHE_SIZE','CONFIG_ESP32S3_DATA_CACHE_SIZE',
                'CONFIG_ESP32S3_TRACEMEM_RESERVE_DRAM','CONFIG_ESP_WIFI_STATIC','CONFIG_ESP_WIFI_DYNAMIC_RX',
                'CONFIG_ESP_WIFI_CACHE_TX','CONFIG_ESP_WIFI_RX_BA_WIN','CONFIG_BT_ENABLED')
        config=[s for s in (project/'sdkconfig').read_text().splitlines() if s.startswith(fields)]
        if not set(flags)<=set((project/'sdkconfig').read_text().splitlines()):
            raise ValueError('unexpected Wi-Fi code placement')
        config.extend(flags)
        if key+str(tx) not in config:
            raise ValueError('unexpected static Wi-Fi TX count')
        symbols=subprocess.check_output(['xtensa-esp32s3-elf-nm','-S',str(elf)],text=True)
        bounds={s.split()[-1]:int(s.split()[0],16) for s in symbols.splitlines()
                if s.split() and s.split()[-1] in ('_heap_start','_iram_end','_data_start','_iram_start')}
        funcs={s.split()[-1]:int(s.split()[1],16) for s in symbols.splitlines()
               if len(s.split())==4 and s.split()[-1].startswith('lc_')}
        required=('lc_init','lc_put','lc_take','lc_pack','lc_wifi_init','lc_reserve')
        if dormant:
            required+=('lc_put_copy','lc_pack_limit',
                     'lc_map_init','lc_map_add','lc_map_seal','lc_turn_at','lc_accept','lc_map_bytes','lc_map_reserve')
        if pools:
            required+=('lc_apply','lc_pool_bytes')
        for name in required:
            if name not in funcs:
                raise ValueError('missing link root '+name)
        stack={line.split()[0].split(':')[-1]:int(line.split()[1])
               for su in target.rglob('*.c.su') if su.name in ('controller.c.su','regional.c.su','dormant.c.su','pools.c.su') for line in su.read_text().splitlines()}
        version=subprocess.check_output([sys.executable,str(sdk/'tools/idf.py'),'--version'],
                                        env=env,text=True).strip()
        return dict(idf=version,license='CC BY 4.0, Jonathan Yantis',
                    toolchain=subprocess.check_output(['xtensa-esp32s3-elf-gcc','-dumpfullversion'],text=True).strip(),
                    image_bytes=elf.with_suffix('.bin').stat().st_size,
                    controller_symbols=funcs,frame_bytes=stack,config=config,sections=report,bounds=bounds)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--tx',choices=(4,5),type=int,default=4)
    cli.add_argument('--dormant',action='store_true',help='link the regional 4/6 controller')
    cli.add_argument('--wifi-code',choices=('both','general','rx','flash'),default='both')
    cli.add_argument('--pools',action='store_true',help='include 4/6 and the radio feature pools')
    args=cli.parse_args()
    print(json.dumps(probe(args.tx,args.dormant,args.wifi_code,args.pools),indent=2,sort_keys=True))
