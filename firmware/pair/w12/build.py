#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Offline W12 observer app. Compile a source snapshot without serial access."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
IDF = 'b774170ff46c393eeb5e495ea37936038d3f4f4f'
LIB = '2325a38a89dd0f0e402c19f67fe910111da1e246'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dependency(name, revision):
    path = Path(os.environ[name]).resolve(strict=True)
    def git(*args):
        return subprocess.check_output(['git', '-C', path, *args], text=True).strip()
    if git('rev-parse', 'HEAD') != revision or git('status', '--porcelain'):
        raise ValueError(f'Expected clean {name} at {revision}')
    return path


def build(ab=False):
    sdk = dependency('IDF_PATH', IDF)
    lib = dependency('RADIOLIB', LIB)
    sources = [HERE / p for p in ('CMakeLists.txt', 'sdkconfig.defaults', 'main/CMakeLists.txt',
                                    'main/radio.cpp', 'main/radio.h', 'main/observer.c', 'main/clock.h', 'main/esp_sk_fit.h',
                                    'main/site.c', 'main/site.h', 'main/w12_ui.c', 'main/w12_display.c', 'main/w12_ui.h')]
    if ab:
        sources += [HERE / p for p in ('w12-ab.csv','sdkconfig.ab','main/trial.c','main/trial.h')]
    sources += [HERE.parent / p for p in ('pair.h', 'plan.c', 'shadow.h', 'follower.h', 'phy.h', 'field.h', 'rf_profile.h',
                                           'diagnostic.h', 'vendor/monocypher.c', 'vendor/monocypher.h')]
    sources.append(ROOT / 'firmware/htv4/main/status.h')
    sources.append(ROOT / 'firmware/htv4/main/render.c')
    local = ROOT / 'artifacts/local'
    local.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(dir=local, prefix='w12-ab-' if ab else 'w12-observer-'))
    print(out, flush=True)
    env = dict(os.environ, IDF_PATH=str(sdk), RADIOLIB=str(lib), IDF_TARGET='esp32s3',
               PYTHONDONTWRITEBYTECODE='1', IDF_COMPONENT_MANAGER='0', IDF_CCACHE_ENABLE='0')
    for key in ('SDKCONFIG', 'SDKCONFIG_DEFAULTS', 'EXTRA_COMPONENT_DIRS', 'PYTHONPATH',
                'CFLAGS', 'CXXFLAGS', 'CPPFLAGS', 'LDFLAGS'):
        env.pop(key, None)
    with tempfile.TemporaryDirectory(prefix='lc-w12-') as tmp, (out/'build.log').open('x') as log:
        scratch = Path(tmp)
        manifest = {}
        for source in sources:
            rel = source.relative_to(ROOT)
            copy = scratch / rel
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, copy)
            manifest[str(rel)] = digest(copy)
        # Optional, display-only local labels. Never inject identifiers,
        # Wi-Fi credentials or enrollment material into tracked source.
        mapping = {}
        if os.environ.get('LC_W12_LABELS'):
            mapping = json.loads(Path(os.environ['LC_W12_LABELS']).read_text())
        if (not isinstance(mapping,dict) or len(mapping)>32 or
            any(len(k)!=16 or not all(c in '0123456789abcdef' for c in k)
                or type(v)!=int or not 0<=v<=255 for k,v in mapping.items())):
            raise ValueError('Invalid display map')
        labels = scratch / HERE.relative_to(ROOT) / 'main/display_cells.inc'
        with labels.open('x') as stream:
            for key,cell in sorted(mapping.items()):
                data=','.join(str(x) for x in bytes.fromhex(key))
                print('{{'+data+'},'+str(cell)+'},',file=stream)
        def run(*args):
            subprocess.run([sys.executable, *args], env=env, cwd=scratch, check=True,
                           stdout=log, stderr=subprocess.STDOUT)
        project = scratch/HERE.relative_to(ROOT)
        options = ['-DSDKCONFIG='+str(scratch/'sdkconfig')]
        if ab:
            options.append('-DSDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.ab')
        run(sdk/'tools/idf.py', '-C', project, '-B', scratch/'build',
            *options, 'build' if ab else 'app')
        app = scratch/'build/loracell_w12.bin'
        run('-m', 'esptool', 'image_info', app)
        if app.stat().st_size > (2097152 if ab else 1048576) or app.read_bytes()[0] != 0xe9:
            raise ValueError('W12 image size or format')
        shutil.copyfile(app, out/'app.bin')
        if digest(app) != digest(out/'app.bin'):
            raise IOError('Image copy mismatch')
        shutil.copyfile(lib/'license.txt', out/'RadioLib-license.txt')
        receipt = dict(profile='W12-LR2021-INVITED-RTT', idf=IDF, radiolib=LIB, sources=manifest,display_map_sha256=digest(labels),
                       size=app.stat().st_size, sha256=digest(app))
        if ab:
            cfg=(scratch/'sdkconfig').read_text().splitlines()
            if any(x+'=y' not in cfg for x in ('CONFIG_PARTITION_TABLE_CUSTOM',
                   'CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE','CONFIG_ESPTOOLPY_FLASHSIZE_16MB')):
                raise ValueError('Missing W12 rollback configuration')
            for x in ('CONFIG_SECURE_BOOT','CONFIG_SECURE_FLASH_ENC_ENABLED',
                      'CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK'):
                if x+'=y' in cfg:
                    raise ValueError('This bench profile makes no eFuse changes')
            for relative in ('bootloader/bootloader.bin','partition_table/partition-table.bin'):
                p=scratch/'build'/relative
                shutil.copyfile(p,out/p.name)
            loader=out/'bootloader.bin'
            table=out/'partition-table.bin'
            if loader.stat().st_size>0x8000 or table.stat().st_size>4096:
                raise ValueError('Boot layout overflow')
            run('-m','esptool','image_info',loader)
            run(sdk/'components/partition_table/gen_esp32part.py',table,out/'decoded.csv')
            receipt.update(profile='W12-AB1-INVITED-RTT',rollback=True,slots=[0x410000,0x610000],
                           bootloader_sha256=digest(loader),table_sha256=digest(table))
        (out/'receipt.json').write_text(json.dumps(receipt, indent=2)+'\n')
        print(receipt['size'], receipt['sha256'])


if __name__ == '__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--ab',action='store_true',help='Separate rollback bench bundle, not a factory app')
    build(cli.parse_args().ab)
