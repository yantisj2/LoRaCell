#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Rebuild paired hooks and the R2 controller, then replay staggered retry experiments."""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=HERE.parents[1])
    parser.add_argument('--data',type=Path)
    parser.add_argument('--jobs',type=int,default=6)
    parser.add_argument('--mode',choices=['quick','audit','full','run'],default='quick')
    parser.add_argument('--sites',choices=['eight','pair'],default='eight')
    parser.add_argument('--policies',nargs='+',default=['baseline','first','roster'])
    parser.add_argument('--start',type=int,default=0)
    parser.add_argument('--stop',type=int,default=1)
    args = parser.parse_args()
    if not __debug__ or args.jobs<=0:parser.error("Enable assertions and use at least one worker.")
    root = args.root.resolve()
    data = args.data or root/'docs/loracell-stagger'
    tools = root/'tools'
    env = dict(os.environ,PYTHONPATH=str(tools))
    with tempfile.TemporaryDirectory() as td:
        for src in (tools/'loracell_onboarding', tools/'loracell_cold', HERE):
            for file in src.glob('*.py'):
                shutil.copyfile(file,Path(td)/file.name)
        def output(script,*cmd):
            return subprocess.check_output([sys.executable,'-B',script,*map(str,cmd)],cwd=td,env=env)
        output('make_link.py',tools)
        output('make_access.py',tools)
        def panel(sites,arms,start,stop):
            return output('stagger.py',*arms,'--sites',sites,'--start',start,'--stop',stop,'--jobs',args.jobs)
        if args.mode=='run':
            sys.stdout.buffer.write(panel(args.sites,args.policies,args.start,args.stop))
            return
        output('test_admission.py')
        if args.mode in ('audit','full'):
            def check_observer(entry):
                received = json.loads(output('audit_stagger.py',entry['panel'],entry['policy'],entry['seed']))
                assert received==entry,(entry,received)
                print('Matched independent observer',entry['panel'],entry['policy'],entry['seed'],flush=True)
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                list(pool.map(check_observer,json.loads((data/'audits.json').read_text())))
        if args.mode=='audit':return
        def key(r):
            return (r['panel'],r['mode'],r['seed'])
        with (data/'runs.csv').open() as f:
            rows = {key(r):r for r in csv.DictReader(f)}
        batches = json.loads((data/'batches.json').read_text())
        if args.mode=='quick':
            batches = [['eight',['baseline','first','roster'],0,1]]
        seen = set()
        for site,arms,start,stop in batches:
            raw = panel(site,arms,start,stop)
            for r in csv.DictReader(raw.decode().splitlines()):
                k = key(r)
                assert k not in seen
                assert r==rows[k],(k,[f for f in r if r[f]!=rows[k].get(f)])
                seen.add(k)
            print(len(seen),'matching four-hour replays',flush=True)
        if args.mode=='full':assert seen==set(rows)
        else:assert len(seen)==3

if __name__=='__main__':
    main()
