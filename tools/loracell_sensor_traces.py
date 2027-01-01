#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived sequences CC BY 4.0.
"""Build anonymous same-value masks. Sources, modifications and attribution in sensor-cache.md."""
import argparse
import csv
import hashlib
import io
from itertools import islice
from pathlib import Path
from zipfile import ZipFile

SOURCES = (
    ('office.zip','4ae3f46aa98eedff564a9f6924d1635173e2fd2c816004342a9be93076d3a81a',
     'datatraining.txt',','),
    ('power.zip','9f84b46ade8a2d8e1286ec4b2b6c2987a45a755c59f263be3b3b3d10dfbda3ff',
     'household_power_consumption.txt',';'),
)


def rows(root,src):
    file,digest,name,delimiter = SOURCES[src]
    path = root/file
    if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
        raise ValueError('Source changed. Check provenance before deriving new fixtures.')
    with ZipFile(path) as z, z.open(name) as raw:
        data=csv.reader(io.TextIOWrapper(raw),delimiter=delimiter)
        next(data)
        return list(islice(data,43200))


def derive(root):
    office,power = rows(root,0),rows(root,1)
    for name,minutes,seq in (
        ('occupancy',3,[v[7] for v in office]),
        ('temperature',3,[round(float(v[2])*10) for v in office]),
        ('climate',3,[(round(float(v[2])*10),round(float(v[3])*2)) for v in office]),
        ('air',3,[(v[2],v[3],v[5]) for v in office]),
        ('laundry',1,[v[7] if '?' not in v else None for v in power]),
        ('electric',1,[(v[2],v[4]) if '?' not in v else None for v in power]),
        ('meter',15,[v[2] if '?' not in v else None for v in power]),
    ):
        # Meter reports cumulative energy. Each positive interval changes the register.
        bits = []
        for i in range(minutes,len(seq),minutes):
            equal = seq[i] is not None and seq[i]==seq[i-minutes]
            if name=='meter':
                equal = all(x is not None and float(x)==0 for x in seq[i-minutes+1:i+1])
            bits.append(str(int(equal)))
        yield name,minutes,len(bits),bits.count('1'),format(int(''.join(bits),2),'x')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    with a.output.open('x',newline='') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow(('stream','minutes','pairs','equal','mask_hex'))
        writer.writerows(derive(a.source))
