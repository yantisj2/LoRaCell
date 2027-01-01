#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Offline consistency checks for a W12 A/B bundle. No ports or write operations."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

LAYOUT = (
    ('nvs',      1,  2,   0x9000,   0x6000),
    ('phy_init', 1,  1,   0xf000,   0x1000),
    ('factory',  0,  0,  0x10000, 0x100000),
    ('ptob_cfg', 1, 64, 0x400000,   0x6000),
    ('otadata',  1,  0, 0x406000,   0x2000),
    ('ota_0',    0, 16, 0x410000, 0x200000),
    ('ota_1',    0, 17, 0x610000, 0x200000),
)


def check(valid, message):
    if not valid:
        raise ValueError(message)


def partitions(data):
    check(len(data) == 0xc00, 'Unexpected partition table length')
    end = 0x9000
    rows = []
    for i in range(0, len(data), 32):
        if data[i:i+16] == b'\xeb\xeb'+14*b'\xff':
            check(hashlib.md5(data[:i]).digest() == data[i+16:i+32] and
                  all(b==255 for b in data[i+32:]), 'Partition checksum or trailing data')
            return tuple(rows)
        magic, typ, sub, offset, size, label, flags = struct.unpack_from('<HBBII16sI', data, i)
        check(magic == 0x50aa and not flags and offset >= end and size and not size % 4096
              and not offset % (4096 if typ else 65536), 'Invalid or overlapping partition')
        end = offset+size
        check(end <= 0x1000000, 'Out of flash')
        rows.append((label.rstrip(b'\0').decode('ascii'), typ, sub, offset, size))
    raise ValueError('Missing partition checksum')


def verify(folder):
    info = json.loads((folder/'receipt.json').read_bytes())
    check(info['profile']=='W12-AB1-INVITED-RTT' and info['rollback'] is True and
          info['slots']==[0x410000,0x610000], 'Wrong trial profile')
    for name, field, limit in [('bootloader.bin','bootloader_sha256',0x8000),
                               ('app.bin','sha256',0x200000),
                               ('partition-table.bin','table_sha256',0xc00)]:
        data = (folder/name).read_bytes()
        check(0<len(data)<=limit and hashlib.sha256(data).hexdigest()==info[field], 'Size or digest')
        if name=='partition-table.bin':
            check(partitions(data)==LAYOUT, 'Unexpected layout')
            continue
        check(data[0]==0xe9 and data[2:4]==b'\x02\x4f' and data[12:14]==b'\x09\x00'
              and data[23]==1 and hashlib.sha256(data[:-32]).digest()==data[-32:],
              'Need a checksummed ESP32-S3 DIO 16 MiB image')
        if name=='app.bin':
            check(info['size']==len(data) and data[32:36]==b'\x32\x54\xcd\xab'
                  and data[80:112].split(b'\0')[0]==b'loracell_w12'
                  and b'W12 SLOT PENDING' in data, 'Unexpected application')
    return info


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('bundle',type=Path)
    result=verify(cli.parse_args().bundle)
    print('W12 AB1 layout and bundle verified',result['size'],'bytes per image')
