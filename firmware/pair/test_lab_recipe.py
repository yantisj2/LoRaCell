# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Offline recipe validation, scheduler replay and simulated owner handoff."""
from contextlib import nullcontext
import json
from pathlib import Path
import tempfile
import time
from unittest.mock import Mock, patch

import diagnostics as diag
import field
import lab_recipe as lab
import loracell_config as config
from test_diagnostics import rejected


def run(root):
    for bad in ('base:1:16:-9','sr:0:16:-9','lr:60:50:-9','mr:1:17:-6','sr:1:16:1','lr:1:16'):
        rejected(lab.trial, bad)
    rejected(lab.Trial, 'sr', True, 16, -9)
    assert lab.trial('lr:59:50:0').seconds == 630
    raw, plans = config.book()
    twin = root/'solo.json'
    diag.write(twin, diag.twin.desired('solo',raw,plans['solo']))
    target = diag.binding(twin,'solo',1)
    options = ['--twin',str(twin),'--node','solo','--match-order','--end-visit',
               '--run','sr:1:16:-9','--run','lr:2:50:-6','--run','mr:1:16:-9']
    owner = Mock(return_value=nullcontext(object()))
    virtual = root/'virtual'
    rejected(lab.main, owner, [str(virtual),*options,'--visit',str(root/'unused')])
    rejected(lab.main, owner, [str(virtual),*options,'--run','mr:1:16:-9'])
    lab.main(owner, [str(virtual),*options])
    owner.assert_not_called()
    paths = sorted(virtual.glob('*/witness.jsonl'))
    orders, ids = [], set()
    assert len(paths) == 3
    for i, path in enumerate(paths):
        doc = json.loads((path.parent/'tower.json').read_bytes())
        report = diag.replay(doc,target)
        assert report['phy_trial']['profile'] == ('sr','lr','mr')[i]
        assert report['record_bytes'] == (16,50,16)[i]
        assert report['last_visit'] == (i == 2)
        assert report['received'] == (1,2,1)[i]
        ids.add(report['session'])
        orders.append(doc['events'][0][1]['order'])
    assert len(ids) == 3 and orders[0] == orders[1] == orders[2]

    # The mock loader supplies no key. Use the real adjacent lease writer.
    visit = root/'visit'
    issued = int(time.time())
    diag.write(visit, dict(issued=issued))
    lease = root/'visit.lease'
    live = [str(root/'live'),*options,'--live','--visit',str(visit),
            '--client-label','demo','--manifest','unused']
    rejected(lab.main, None, live)
    with patch.object(diag,'desired_image'), patch.object(field,'load_visit') as load, \
         patch.object(field,'run') as arm, patch.object(lab.time,'sleep') as sleep:
        load.return_value = (None,7,issued+1800,-9)
        rejected(lab.main, owner, live)
        load.return_value = (None,7,issued+100,-6)
        rejected(lab.main, owner, live)
        load.return_value = (None,7,issued+1800,-6)
        diag.write(lease, dict(issued=issued,start=issued,runs=6,closed=False))
        rejected(lab.main, owner, live)
        owner.assert_not_called()
        lease.unlink()
        def simulate(port, path, visit, beats, size, drive, profile, last, *, order_ref):
            i = arm.call_count-1
            assert order_ref == (orders[0] if i else None)
            lines = paths[i].read_text().splitlines()
            plan = json.loads(lines[0])
            plan[2]['start'] = issued - issued%10
            path.write_text('\n'.join([json.dumps(plan), *lines[1:]])+'\n')
        arm.side_effect = simulate
        lab.main(owner, live)
        owner.assert_called_once_with('H')
        assert arm.call_count == 3 and [c.args for c in sleep.call_args_list] == [(12,),(12,)]
        status = json.loads(lease.read_bytes())
        assert status['runs'] == 3 and status['closed']

        lease.unlink()
        arm.reset_mock()
        live[0] = str(root/'missing')
        with patch.object(diag,'replay',return_value=dict(received=0,reported_turns={})):
            rejected(lab.main, owner, live)
        assert arm.call_count == 1 and not lease.exists()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
    print('PASS virtual QKA recipes, visit limits, matched channels and final stop')
