#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation datasets CC BY 4.0.
"""Run 24-site traffic through a common receipt policy and receiver model."""
from unittest.mock import patch
from functools import partial
import json
import sys

import loracell_recovery as rec
from loracell_recovery import dl, shared, d
import loracell_equal as eq

CONTROL = dl.job
PLANS = ('range','range4','faster','expanded',*d.MODES)
LEVELS = ('plus','eighth','quarter','half','event','ten','double')
SEEDS = rec.MATCHED[:4]


class Wide(rec.RecoveryOps, shared.Recovery, eq.Expanded):
    """Preserve the 36/48-board calendars and meter each actual transmitter."""
    recovery_config = rec.RECOVERY
    meter_boards = True

    def install(self):
        super().install()
        self.a.copies=4
        self.delayed=True
        self.repair_limit=6
        for queue in self.router.up+self.router.down:
            queue.custody=shared.GroupCustody()


def trial(args,uniform=False):
    plan,g,level,seed,folder=args
    if folder is None:raise ValueError('Supply a fresh --cache for this workload')
    if plan in d.MODES and not uniform:
        return CONTROL(args)
    prefix='steady' if uniform else 'service'
    path=folder/f'{prefix}-{plan}-{g}-{level}-{seed}.json'
    if path.is_file():return json.loads(path.read_text())
    with patch.object(d,'demand',d.DEMAND if uniform else d.demand):
        if plan in d.MODES:
            result=CONTROL((plan,g,level,seed,None))
        elif plan in ('range','range4'):
            # Recovery.job calls the delivery observer. Keep it independent of
            # the driver installed by main in the parent process.
            with patch.object(dl,'job',CONTROL):
                result=rec.job(('room',plan,g,level,seed,None))
        else:
            with patch.object(eq,'Expanded',Wide),patch.object(rec.Queue,'next_packet',rec.pack):
                result=CONTROL((plan,g,level,seed,None))
    with path.open('x') as f:json.dump(result,f)
    return result


if __name__=='__main__':
    uniform='--steady' in sys.argv
    if uniform:sys.argv.remove('--steady')
    with patch.object(dl,'job',partial(trial,uniform=uniform)):
        dl.main()
