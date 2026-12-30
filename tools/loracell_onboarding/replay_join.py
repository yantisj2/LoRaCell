#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulated data CC BY 4.0.
"""Regenerate paired modules outside the checkout and check archived observations."""
from pathlib import Path
import argparse,csv,json,os,shutil,sys,subprocess,tempfile
HERE=Path(__file__).resolve().parent
cli=argparse.ArgumentParser(description=__doc__)
cli.add_argument('--root',type=Path,default=HERE.parents[1])
cli.add_argument('--jobs',type=int,default=8)
cli.add_argument('--mode',choices=('quick','month','observe','full'),default='quick')
args=cli.parse_args()
assert __debug__ and args.jobs>0
tools=args.root.resolve()/'tools'
data=HERE if (HERE/'runs.csv').exists() else tools.parent/'docs/loracell-onboarding'
assert (tools/'loracell_transition.py').exists()
def key(r):return r['variant'],r['seed']
with (data/'runs.csv').open() as f:
    reference={key(r):r for r in csv.DictReader(f)}
with tempfile.TemporaryDirectory() as work:
    wd=Path(work)
    for p in HERE.glob('*.py'):shutil.copy(p,wd/p.name)
    env={**os.environ,'PYTHONPATH':str(tools)}
    def run(*argv):
        return subprocess.check_output([sys.executable,'-B',*argv],env=env,cwd=wd)
    run('make_link.py',str(tools))
    run('make_access.py',str(tools))
    run('test_admission.py')
    seen=set()
    def panel(arms,start,stop):
        raw=run('network.py',*arms,'--jobs',str(args.jobs),'--start',str(start),'--stop',str(stop))
        for r in csv.DictReader(raw.decode().splitlines()):
            k=key(r)
            assert k not in seen
            seen.add(k)
            assert r==reference[k],(k,[c for c in r if r[c]!=reference[k].get(c)])
        print(len(seen),'network trials matched',flush=True)
    if args.mode=='quick':
        panel(['base','storm500','safe_pair','safe_eight'],0,1)
    if args.mode in ('month','full'):
        assert run('month.py')==(data/'month.csv').read_bytes()
        print('96 calendar runs matched',flush=True)
    if args.mode in ('observe','full'):
        for name in ('pair','eight','storm'):
            obj=json.loads(run('observe.py','safe_'+name,'61305'))
            assert obj==json.loads((data/(name+'-audit.json')).read_text())
            print(name,'end-to-end audit matched',flush=True)
    if args.mode=='full':
        panel(sorted({arm for arm,seed in reference}),0,12)
        panel(sorted({arm for arm,seed in reference if int(seed)>=61441}),16,28)
        assert seen==set(reference)
