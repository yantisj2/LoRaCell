# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Replay captured ten-second carrier observations through the C shadow clock."""
import argparse
from collections import defaultdict
from pathlib import Path
import json
import subprocess
import tempfile
import phase

HERE=Path(__file__).resolve().parent


def replay(data,cal,program):
    # Extend successive counters before fitting. This bench reads at least
    # every second. No receiver PPS labels or periods are passed to C.
    ops=[]
    counter=last=0
    def event(raw):
        nonlocal counter,last
        counter+=(raw-last)&phase.MASK
        last=raw
        return counter
    anchor={a.n//2:a for a in data['anchors'] if a.carrier}
    assert anchor
    pending=None
    start=data['plan']['start']*10**9
    for s,pulse in enumerate(data['pps']['T']):
        ops.append(f'Q {event(pulse)}')
        if s not in anchor:
            continue
        a=anchor[s]
        if pending and s-pending[0]<=30:
            ops.append(f'A {pending[1]} {pending[2]}')
        ref=start+s*10**9+round((a.tx_end-a.air+cal[a.key])*1000)
        pending=(s,event(a.raw),ref)
    out=subprocess.check_output([program],text=True,input='\n'.join(ops)+'\n').splitlines()
    assert len(out)==len(data['pps']['T'])
    errors=[abs(int(v)-start-s*10**9)/1000 for s,v in enumerate(out) if v!='-']
    return dict(expected=len(out),unscored=len(out)-len(errors),**phase.summary(errors))


def build(tmp):
    exe=Path(tmp)/'clock'
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-O2',HERE/'shadow.c',
                    '-o',exe,'-lm'],check=True)
    epoch=1700000000000000000
    # Reject duplicate captures. Do not establish time until three reports.
    rows=''.join(f'A {n*160000000} {epoch+n*10**10}\nQ {n*160000000+16000000}\n'
                 for n in range(3))
    rows+=f'Q {82*16000000}\n'
    assert subprocess.check_output([exe],text=True,input=rows).splitlines()==[
        '-','-',str(epoch+21*10**9),'-']
    assert subprocess.run([exe],text=True,input='A 1 1\nA 1 1\n').returncode==2
    return exe


def validate(training,holdout):
    if not __debug__:
        raise RuntimeError('Assertions required')
    a,b=phase.read(training),phase.read(holdout)
    assert a['plan']['id']!=b['plan']['id']
    assert a['plan']['start']+a['plan']['count']/2<=b['plan']['start']
    groups=defaultdict(list)
    for x in a['anchors']:
        groups[x.key].append(x.lag('header'))
    cal={k:phase.middle(v) for k,v in groups.items()}
    with tempfile.TemporaryDirectory() as tmp:
        return replay(b,cal,build(tmp))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('training',type=Path)
    p.add_argument('holdout',type=Path)
    args=p.parse_args()
    print(json.dumps(validate(args.training,args.holdout),indent=2))
