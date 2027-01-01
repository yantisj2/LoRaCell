#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Measurements CC BY 4.0.
"""Compile only a standalone relocatable object or a host simulation library."""
from pathlib import Path
import ctypes as ct
import subprocess
import tempfile

SOURCE=Path(__file__).with_name('loracell_join.c')
FLAGS=['-Os','-std=c11','-Wall','-Wextra','-Werror','-fno-common']


def host(folder):
    dest=Path(folder)/'join.so'
    subprocess.run(['cc',*FLAGS,'-shared','-fPIC',str(SOURCE),'-o',str(dest)],check=True)
    lib=ct.CDLL(str(dest))
    lib.lc_choose.argtypes=[ct.c_uint32]*3+[ct.c_uint8]*2
    return lib


def size():
    prefix='xtensa-esp32s3-elf-'
    with tempfile.TemporaryDirectory() as folder:
        out=Path(folder)/'join.o'
        subprocess.run([prefix+'gcc',*FLAGS,'-fstack-usage','-c',str(SOURCE),'-o',str(out)],check=True)
        print(subprocess.check_output([prefix+'gcc','-dumpfullversion'],text=True).strip())
        print(subprocess.check_output([prefix+'size','-A',str(out)],text=True).replace(str(out),'join.o'))
        for line in out.with_suffix('.su').read_text().splitlines():
            print(line.split(':')[-1])


if __name__=='__main__':
    size()
