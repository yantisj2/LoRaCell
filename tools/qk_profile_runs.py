#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Reproduce homogeneous-load comparisons across mixed coverage areas."""
import argparse
import json

import qk_profiles as profiles


def cases(suite):
    sensing = '--groups --load 0 --receipts 0 --sensors 1'
    if suite=='venue':
        base = ('--day --period 5 --groups --sensors 1 --load .25 --receipts 0 --broadcasts 2 '
                '--persistence .5 --bridge-depth 256 --group-reserve 8')
        plan = ' --adaptive --flex --depth 16 --cache 128 --chat-repairs 7 --chat-gap 2 --venue-plan'
        yield 'fixed',base
        yield 'venue',base+plan
        yield 'persistent',base+plan+' --persistence .9'
    elif suite=='flex':
        base = ('--day --period 5 --groups --sensors 1 --load .25 --receipts 0 --broadcasts 2 '
                '--persistence .5 --bridge-depth 256 --group-reserve 8 --adaptive --flex '
                '--depth 16 --cache 128 --chat-repairs 7')
        for opt in ('','--chat-gap 2','--chat-gap 2 --chat-copies 3','--chat-gap 2 --persistence .9'):
            yield 'flex',f'{base} {opt}'
    elif suite=='day':
        base = ('--day --period 5 --groups --sensors 1 --load .25 --receipts 0 --broadcasts 2 '
                '--persistence .5 --bridge-depth 256 --group-reserve 8')
        for opt in ('','--adaptive','--adaptive --chat-repairs 7','--adaptive --chat-copies 4 --chat-gap 2 --chat-repairs 5'):
            yield 'day',f'{base} {opt}'
    elif suite=='conversation':
        base = f'{sensing} --period 5 --group-slots 12 --broadcasts 2'
        for option in ('','--chat-copies 4 --chat-gap 2','--chat-copies 6 --chat-gap 2',
                       '--chat-repairs 7','--chat-copies 3 --chat-repairs 6'):
            yield 'chat',f'{base} --persistence .5 {option}'
        for persistence in (0,.9):
            yield 'stress',f'{base} --persistence {persistence} --chat-repairs 7'
    elif suite=='fades':
        base = f'{sensing} --period 5 --group-slots 12 --broadcasts 2'
        for opt in ('--broadcasts 1','','--repeat-on SR,LR','--persistence .5',
                    '--persistence .5 --repeat-gap 2','--persistence .9',
                    '--persistence .9 --repeat-gap 3','--regional 60 --event 60'):
            yield 'fades',f'{base} {opt}'
    elif suite=='capacity':
        base = f'{sensing} --frame sensor --period 1 --history 3 --bridge-depth 256 --group-reserve 8 --broadcasts 2 --group-slots 12'
        for opt in ('','--history 4','--edge lr-ip','--edge sr-ip','--long-share 2',
                    '--long-share 2 --frame balanced --copies 1'):
            yield 'capacity',f'{base} {opt}'
    elif suite=='fast':
        for frame,history in (('sensor',3),('balanced',3),('sensor',1),('sensor',2)):
            yield frame,f'{sensing} --period 1 --history {history} --frame {frame} --broadcasts 2 --group-slots 12'
        for option in ('--long-share 2','--record 48','--edge sr-ip','--export .5'):
            yield 'stress',f'{sensing} --period 1 --history 3 --frame sensor --broadcasts 2 --group-slots 12 {option}'
    elif suite=='repeat':
        for opt in ('','--broadcasts 2','--broadcasts 2 --group-slots 12',
                    '--broadcasts 2 --group-slots 12 --regional 60 --event 60',
                    '--broadcasts 2 --group-slots 12 --trunk-loss .15 --ble-outage .05',
                    '--broadcasts 2 --group-slots 12 --long-share 2',
                    '--broadcasts 2 --group-slots 12 --copies 12'):
            yield 'repeat',f'{sensing} --period 5 {opt}'
    elif suite=='sensors':
        for period in (5,3,2,1):
            yield 'interval', f'{sensing} --period {period}'
        for edge in ('direct','lr-ip','sr-ip'):
            for period in (2,1):
                yield edge, f'{sensing} --period {period} --edge {edge}'
        for opt in ('--record 48', '--long-share 2','--trunk-loss .15 --ble-outage .05',
                    '--sensor-retries 0','--export .25','--export 0'):
            yield 'stress',f'{sensing} --period 2 {opt}'
    elif suite=='groups':
        for copies in (1,3,6,12):
            yield 'size', f'{sensing} --copies {copies} --period 5'
        for regional,event in ((12,24),(30,30),(60,60),(120,120)):
            yield 'chat',f'{sensing} --period 5 --regional {regional} --event {event}'
        for opt in ('--long-share 2','--long-share 4','--trunk-loss .15 --ble-outage .05',
                    '--record 48','--areas MR-LR-SR --copies 8','--areas MR,MR,MR,MR-LR-SR --copies 4'):
            yield 'stress',f'{sensing} --period 5 {opt}'
    elif suite=='messages':
        for copies in (1,3,6,12):
            yield 'size',f'--copies {copies} --groups'
        for load in (.5,.75,1,1.25,1.5):
            yield 'load',f'--load {load} --groups'
        for opt in ('--receipts 1','--receipts 0','--local .5,.5,.1','--period 5',
                    '--period 5 --load .5','--period 5 --load .25 --receipts 0'):
            yield 'stress',f'--groups {opt}'
    elif suite in ('pair','queue'):
        depth = 4 if suite=='pair' else 32
        for receipts in (0,1):
            for lanes in (0,7,11,15):
                yield 'pair', (f'--copies 1 --pair-rate 240 --pair-lanes {lanes} '
                               f'--load 0 --receipts {receipts} --depth {depth}')
        for rate in (120,240,360):
            yield 'busy', (f'--groups --copies 1 --pair-rate {rate} --pair-lanes 15 '
                           f'--load .5 --receipts 0 --depth {depth}')
    elif suite=='mixed':
        for opt in ('','--edge lr-ip','--edge sr-ip','--edge direct','--long-share 2'):
            yield 'mixed',f'--groups --period 5 --sensors 1 --load .5 --receipts 0 {opt}'
        for opt in ('--copies 1','--copies 3','--copies 12'):
            yield 'size',f'--groups --period 5 --sensors 1 --load .5 --receipts 0 {opt}'


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('suite',choices=['sensors','groups','messages','pair','queue','mixed','fast','repeat','capacity','fades','conversation','day','flex','venue'])
    p.add_argument('--hours',type=int,default=24)
    p.add_argument('--trials',type=int,default=2)
    p.add_argument('--seed',type=int,default=1710)
    a=p.parse_args()
    for label,opts in cases(a.suite):
        argv=f'{opts} --hours {a.hours} --trials {a.trials} --seed {a.seed} --json'.split()
        r=profiles.simulate(profiles.arguments(argv))
        print(json.dumps(dict(label=label,argv=argv,**r),separators=(',',':')),flush=True)
