#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Measurements CC BY 4.0.
"""Future reporting budget only. No reports are emitted by a tower."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

from loracell_config import require
from loracell_core_sync import Mirror, SEEDS, S, PERIOD, parcel, save

# One site representative per interval. All counts cover a finalized cohort.
WIRE = struct.Struct('>BBHIIII14H')
FIELDS = ('flags node boot end generation plan seconds dm dm10 confirmed sensors landed '
          'critical critical_done listeners heard tx_ds queue_peak drops retries').split()
assert WIRE.size == 48


def encode(values):
    require(set(values) == set(FIELDS), 'Wrong fields')
    data = WIRE.pack(1, *(values[f] for f in FIELDS))
    require(decode(data) == values, 'Unrepresentable report')
    return data


def decode(data):
    schema,*c = WIRE.unpack(data)
    row = dict(zip(FIELDS,c,strict=True))
    require(schema==1 and row['node'] and row['seconds'] and row['generation'] and row['plan'],
            'Invalid report header')
    for num,den in [('dm10','dm'),('confirmed','dm'),('landed','sensors'),
                    ('critical_done','critical'),('heard','listeners')]:
        require(row[num] <= row[den], 'Invalid counter')
    return row


def totals(expected, records):
    """One authenticated home at a time. Never convert missing reports to successes."""
    wanted = set(expected)  # (reporter, cohort end, duration, plan, config generation)
    seen, conflict = {}, set()
    counts = Counter()
    for data in records:
        row = decode(data)
        key = tuple(row[f] for f in ('node','end','seconds','plan','generation'))
        require(key in wanted, 'Unexpected reporting scope')
        if row['flags'] or (key in seen and data!=seen[key]):
            conflict.add(key)
        seen[key] = data
    for key in seen.keys()-conflict:
        row = decode(seen[key])
        counts.update({f:row[f] for f in FIELDS[7:] if f!='queue_peak'})
        counts['queue_peak'] = max(row['queue_peak'],counts['queue_peak'])
    counts.update(expected=len(wanted),usable=len(seen)-len(conflict),missing=len(wanted-seen.keys()),
                  invalid=len(conflict))
    return counts


def budget(trace, link, seconds, batch):
    # 24 aligned reports have already reached one trusted aggregator.
    # Expire an unsent batch after one period. No retries, no receipts.
    m = Mirror(trace,link)
    air = parcel(*([WIRE.size]*batch))[1]
    offered = sent = arrived = 0
    for start in range(0,PERIOD,seconds*S):
        end = start + seconds*S
        offered += 24
        for _ in range(24//batch):
            if m.edges[0][0].at(start+40000)+air+40000>end:
                break
            ok,_ = m.path(start,air)
            sent += batch
            arrived += batch*int(ok)
    return dict(seed=trace['seed'],link=link,period_s=seconds,batch=batch,
                offered=offered,expired=offered-sent,lost=sent-arrived,arrived=arrived,
                frames=m.stats['frames'],air_s=round(m.stats['radio_us']/S,6))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('traces',type=Path)
    cli.add_argument('output',type=Path)
    a=cli.parse_args()
    traces=[json.loads((a.traces/f'{i}.json').read_text()) for i in SEEDS]
    save(a.output,(budget(t,link,seconds,batch) for link in ('01','23','03')
                   for seconds in (60,300,900) for batch in (1,4) for t in traces))
