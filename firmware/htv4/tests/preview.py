# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Exercise the board renderer and write an enlarged OLED preview with synthetic inputs."""
from pathlib import Path
import argparse
import struct
import subprocess
import tempfile
import zlib

ROOT=Path(__file__).resolve().parents[3]
APP=ROOT/'firmware/htv4/main'
SRC=ROOT/'tools/loracell_r2'

def png(data,output):
    assert len(data)==10*1024
    def chunk(kind,body):
        return struct.pack('>I',len(body))+kind+body+struct.pack('>I',zlib.crc32(kind+body))
    raw=bytearray()
    for y in range(5*80):
        row=bytearray([0])
        for x in range(2*144):
            idx=(y//80)*2+(x//144)
            i,j=x%144-8,y%80-8
            color=b'\x0a\x13\x1b'
            if 0<=i<128 and 0<=j<64:
                on=data[idx*1024+i+128*(j//8)]&(1<<(j%8))
                color=b'\x8e\xe6\xff' if on else b'\x00\x04\x08'
            row.extend(color*3)
        raw.extend(row*3)
    header=struct.pack('>IIBBBBB',864,1200,8,2,0,0,0)
    output.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',header)+chunk(b'IDAT',zlib.compress(raw,9))+chunk(b'IEND',b''))

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    cli.add_argument('--cc',default='cc')
    cli.add_argument('--sanitize',action='store_true')
    a=cli.parse_args()
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'diagnostics'
        flags=['-fsanitize=address,undefined','-fno-sanitize-recover=all'] if a.sanitize else []
        subprocess.run([a.cc,'-Wall','-Wextra','-Werror','-std=c11','-O2',*flags,'-I',APP,'-I',SRC,
                        APP/'status.c',APP/'render.c',APP/'check.c',SRC/'regional.c',SRC/'dormant.c',
                        SRC/'pools.c',Path(__file__).with_name('diagnostics.c'),'-o',exe],check=True)
        png(subprocess.check_output([exe]),a.output)
