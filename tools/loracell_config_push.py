#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Measurements CC BY 4.0.
"""Replay an isolated config transfer through unused R2 appointments."""
import argparse
import csv
import json
from pathlib import Path
from loracell_config_binary import HEADER, SIGNATURE, CAP, CHUNK, packets
from loracell_core_sync import S, SEEDS, Mirror, percentile, save, LINKS


def transfer(t, link, size):
    # Use confirmed delivery for each chunk. Final reply allows for verification.
    mirror=Mirror(t,link)
    mirror.size=CHUNK  # 16-byte fragment header replaces the registry header.
    start=4500*S if link=='03' else 0
    mirror.end=start
    for air in packets(size):
        mirror.air=air
        mirror.copy(1)
    return (mirror.end-start)/S,mirror.stats['radio_us']/S,mirror.stats['frames']


def summary(traces,images):
    binary=[int(r['signed_bytes']) for r in images]
    text=[int(r['active_text_bytes'])+HEADER.size+SIGNATURE for r in images]
    for case,size in [('median',percentile(binary,50)),('largest',max(binary)),
                      ('median-text',percentile(text,50)),('largest-text',max(text)),('ceiling',CAP)]:
        for link in LINKS:
            samples=[transfer(t,link,size) for t in traces]
            times,air,frames=zip(*samples)
            yield dict(profile=case,size=size,link=link,parts=len(packets(size)),runs=len(samples),
                       median_s=round(percentile(times,50),3),worst_s=round(max(times),3),
                       mean_air_s=round(sum(air)/len(air),3),worst_rf_frames=max(frames))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('traces',type=Path)
    cli.add_argument('images',type=Path)
    cli.add_argument('output',type=Path)
    a=cli.parse_args()
    traces=[json.loads((a.traces/f'{i}.json').read_text()) for i in SEEDS]
    with a.images.open(newline='') as f:
        save(a.output,summary(traces,list(csv.DictReader(f))))
