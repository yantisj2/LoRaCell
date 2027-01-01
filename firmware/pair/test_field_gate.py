# Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Offline scorecard regression tests using compiled host radios."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile

import carrier
import diagnostics as d
import field_gate as gate
from test_diagnostics import rejected, seal


def run(root):
    target = dict(access='access cell 1 profile sr channel-slot 1')
    labels = dict(client='A', placement='fixture', issuer='test')
    assert not gate.threshold(999, 1000) and gate.threshold(1000, 1001)
    for calendar in ('sr', 'lr', 'mr'):
        folder = root / calendar
        doc = d.collect_field('snapshot', target, folder, 50, None, None,
                              pattern=calendar, client_label='A')
        score = gate.score(folder, target, calendar=calendar, **labels)
        assert score['confirmed'] == score['planned'] == 58
        assert score['reported'] == dict(confirmed=29, planned=29, outside_coverage=29)
        assert score['watch_above_999_per_1000'] is None and not score['field_service_qualified']
        assert not score['half_load_qualified'] and not score['timing_qualified']
        assert score['scheduled_rf_us'] < 10_000_000
        tc = score['usb']['tc_compare']
        assert tc['commands'] == 58 and len(tc['by_slot']) == 29
        reference = carrier.score(folder / 'witness.jsonl')
        for sf, values in reference['compare_by_sf'].items():
            assert tc['by_sf'][sf]['abs_us'] == values['abs_us']
        rejected(gate.score, folder, target, calendar='five', **labels)
        rejected(gate.score, folder, {}, calendar=calendar, **labels)
        rejected(gate.score, folder, target, calendar=calendar, **dict(labels, client='B'))

    def save(where, body):
        (where / 'tower.json').write_text(json.dumps(seal(body)))

    args = dict(calendar='mr', **labels)
    save(folder, dict(doc, origin='bench'))
    rejected(gate.score, folder, target, **args)
    bad = deepcopy(doc)
    event = next(e for e in bad['events'] if str(e[1]).startswith('L '))
    fields = event[1].split()
    fields[15:17] = ['3', '8']
    event[1] = ' '.join(fields)
    save(folder, bad)
    rejected(gate.score, folder, target, **args)
    witness = folder / 'witness.jsonl'
    witness.rename(folder / 'saved')
    score = gate.score(folder, target, **args)
    assert score['tower']['trigger_exceptions'] == [[91, 3, 8]]
    assert score['confirmed'] is score['usb'] is None
    save(folder, doc)
    later = deepcopy(doc)
    q = later['events'][0][1]
    old = q['id']
    q['start'] += 80
    q['id'] = 'abcd' + old[4:]
    for event in later['events'][1:]:
        event[1] = event[1].replace(' '+old+' ', ' '+q['id']+' ')
    for key in ('probes', 'radio'):
        later[key] = [m.replace(' '+old+' ', ' '+q['id']+' ') for m in later[key]]
    next_run = root / 'next'
    next_run.mkdir()
    counts = [2 * int(carrier.uplink(j, 'mr')) for j in range(30)]
    counts[1] -= 1
    later['closures'] = [f"Z {q['id']} {old} {bytes(counts).hex()}"]
    save(next_run, later)
    closed = gate.score(folder, target, following=next_run, **args)
    assert closed['confirmed'] == 57 and closed['failed_by_slot'] == {1: 1}
    (folder / 'saved').rename(witness)
    rejected(gate.score, folder, target, following=next_run, **args)

    fault = root / 'fault'
    fault.mkdir()
    path = fault / 'witness.jsonl'
    d.field.virtual(path, 6, 50, pattern='five', faults=True)
    d.write(fault / 'tower.json', d.capture(path, target, 'virtual'))
    score = gate.score(fault, target, calendar='five', **labels)
    assert (score['confirmed'], score['planned']) == (141, 174)
    assert len(score['usb']['failed']) == sum(score['failed_by_slot'].values()) == 33
    assert score['usb']['failed'][1]['reason'] == 'receipt missed'
    plan = dict(order=list(range(32)), pattern='sr')
    raw = 0xffffffff - 10
    pulses = {30: raw, 31: 15999989, 32: 15999989}
    samples = gate.offsets(plan, pulses, [(91, (raw+376000*16-96) & 0xffffffff), (93, 1)])
    assert samples['outside_5us'] == [dict(seq=91, signed_us=-6)]
    assert samples['unscored_sequences'] == [93]


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
    print('PASS field scorecard profiles, proof gaps, conflicting evidence and PPS offsets')
