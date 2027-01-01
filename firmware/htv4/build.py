#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Build only the S3R2 diagnostic application. Never select a port or write a device."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
SOURCE=Path('firmware/htv4')
CTRL=Path('tools/loracell_r2')
IMAGE='loracell-htv4-r2-diag4.bin'
LIMIT=0x140000

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def build(dest):
    idf=Path(os.environ['IDF_PATH'])/'tools/idf.py'
    env=dict(os.environ,IDF_TARGET='esp32s3',IDF_COMPONENT_MANAGER='0',
             IDF_CCACHE_ENABLE='0',PYTHONDONTWRITEBYTECODE='1')
    for key in ('SDKCONFIG','SDKCONFIG_DEFAULTS','EXTRA_COMPONENT_DIRS','PYTHONPATH'):
        env.pop(key,None)
    cli=[sys.executable,str(idf)]
    version=subprocess.check_output(cli+['--version'],env=env,text=True).strip()
    if version!='ESP-IDF v5.5.5':
        raise ValueError('Expected ESP-IDF v5.5.5')
    files=[SOURCE/'sdkconfig.defaults',SOURCE/'CMakeLists.txt']
    files+=[SOURCE/'main'/name for name in ('main.c','check.c','bench.c','bench.h','board.c','radio.c','radio.h','render.c','status.c','status.h','CMakeLists.txt')]
    files+=[CTRL/(name+ext) for name in ('regional','dormant','pools') for ext in ('.c','.h')]
    files+=[CTRL/'controller.h']
    if dest.exists(): raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(prefix='htv4-app-') as directory:
        tmp=Path(directory)
        for rel in files:
            (tmp/rel).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ROOT/rel,tmp/rel)
        out=tmp/'out'
        result=subprocess.run(cli+['-C',str(tmp/SOURCE),'-B',str(out),'app'],
                    env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        if result.returncode:
            print(result.stdout[-5000:],file=sys.stderr)
            result.check_returncode()
        lines=set((tmp/SOURCE/'sdkconfig').read_text().splitlines())
        required={'CONFIG_IDF_TARGET_ESP32S3=y','CONFIG_SPIRAM_MODE_QUAD=y','CONFIG_ESPTOOLPY_FLASHSIZE_16MB=y',
                  'CONFIG_ESP_WIFI_STATIC_TX_BUFFER_NUM=5','CONFIG_ESP_WIFI_STATIC_RX_BUFFER_NUM=6',
                  'CONFIG_ESP_WIFI_IRAM_OPT=y','# CONFIG_ESP_WIFI_RX_IRAM_OPT is not set',
                  '# CONFIG_ESP_WIFI_NVS_ENABLED is not set','CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y'}
        if not required<=lines: raise ValueError(sorted(required-lines))
        image=out/'loracell_htv4.bin'
        symbols=subprocess.check_output(['xtensa-esp32s3-elf-nm',str(image.with_suffix('.elf'))],env=env,text=True)
        addresses={s.split()[2]:int(s.split()[0],16) for s in symbols.splitlines() if len(s.split())==3}
        needed={'app_main','field_check','bench_round','rx_step','lc_apply','lc_pack_limit','lc_accept','lc_reserve','render','esp_wifi_init','usb_serial_jtag_driver_install','usb_serial_jtag_read_bytes'}
        if needed-addresses.keys() or 'esp_wifi_start' in addresses:
            raise ValueError('Unexpected field application link')
        frames={line.split()[0].split(':')[-1]:int(line.split()[1])
                for f in (out/'esp-idf/main').rglob('*.su') for line in f.read_text().splitlines()}
        size=image.stat().st_size
        if not (0<size<=LIMIT and image.read_bytes()[0]==0xe9 and frames):
            raise ValueError('Invalid app image or missing stack records')
        receipt=dict(profile='Heltec WiFi LoRa 32 V4.3 S3R2, L76K RX39 PPS41, optional RX self-test',
                     sdk=version,gcc=subprocess.check_output(['xtensa-esp32s3-elf-gcc','-dumpfullversion'],env=env,text=True).strip(),
                     application=IMAGE,bytes=size,slot_limit=LIMIT,sha256=sha(image),
                     static_data=addresses['_heap_start']-addresses['_data_start'],
                     iram_span=addresses['_iram_end']-addresses['_iram_start'],
                     individual_stack_frames=frames,checked_config=sorted(required),
                     sources={str(rel):sha(tmp/rel) for rel in files},hardware_tested=False)
        dest.mkdir(parents=True)
        shutil.copyfile(image,dest/IMAGE)
        if sha(dest/IMAGE)!=receipt['sha256']:raise ValueError('Copy mismatch')
        (dest/'build.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
        print(IMAGE,size,receipt['sha256'])

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    build(p.parse_args().output)
