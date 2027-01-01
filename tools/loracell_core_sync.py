#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original data CC BY 4.0.
"""Replay a two-member directory over idle slots from the native R2 controller."""
import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
import csv
import json
from math import ceil
from pathlib import Path
from random import Random

import loracell_core_store as store
from loracell_core_trace import LAN, SEEDS, SPAN, S, r2
from loracell_interregion import parcel

DAY = 86400*S
PERIOD = SPAN*S
WRITE = 40000  # Scenario allowance for durable write, verification and turnaround.
INTERVAL = 10*S
ACK = parcel(48)[1]
LINKS = ('wifi','23','01','03','012')
REGISTRY, POLICY = store.SEALED, store.RECORD
FIELDS = ('row_type rows window gap_s loss_pct').split()


class Stream:
    """One direction uses a subset of preexisting idle appointments only."""
    def __init__(self, slots, seed, loss, gap):
        if not slots or not 0 <= slots[0] <= slots[-1] < PERIOD:
            raise ValueError('No usable appointments')
        self.slots, self.gap, self.ready = slots, gap, 0
        self.noise = Random(seed)
        self.loss = loss

    def at(self, floor):
        cycles, offset = divmod(max(self.ready, floor), PERIOD)
        j = bisect_left(self.slots, offset)
        if j == len(self.slots):
            j = 0
            cycles += 1
        return self.slots[j]+cycles*PERIOD

    def send(self, floor):
        at = self.at(floor)
        self.ready = at+self.gap
        return at, self.noise.random() >= self.loss


class Mirror:
    """Single writer. A missing receipt never advances the durable cursor."""
    def __init__(self, trace, link, size=REGISTRY, gap=10, loss=3):
        self.wifi = link == 'wifi'
        self.size = size
        self.air = parcel(48,*([48]*ceil(size/48)))[1]
        assert self.air+30000 <= 355888 and self.air <= 400000
        self.stats = Counter()
        self.end = 0
        self.edges = []
        seed = trace['seed']*100
        if self.wifi:
            self.gaps = Stream(trace['wifi'],seed,0,S)
            self.rng = Random(seed+1)
        else:
            if gap < 10:
                raise ValueError('At most one scheduled packet per direction per beat')
            for a,b in zip(link, link[1:]):
                self.edges.append(tuple(Stream(trace['free'][e],seed+int(e),loss/100,gap*S)
                                        for e in (a+b,b+a)))

    def local(self, n):
        # 48 B header and up to 4 sealed records. One transfer and a
        # separate durable acknowledgement. Never claim more than 5 buffers.
        assert 48+n*self.size <= 512
        while True:
            t,_ = self.gaps.send(self.end)
            attempts = 0
            for _ in range(2):
                success = False
                for _ in range(min(3,5-attempts)):
                    attempts += 1
                    self.stats['wifi_attempts'] += 1
                    if self.rng.random() >= r2.tr.WIFI_LOSS:
                        success = True
                        break
                if not success:
                    break
            else:
                self.end = t+attempts*LAN+WRITE
                return
            self.stats['retries'] += 1
            self.end = t+S

    def block(self, n):
        # One row per forward parcel. The last in a pass solicits a
        # cumulative durable bitmap. After silence send a status query.
        # Each hop is store-and-forward, with one outstanding batch.
        missing = set(range(n))
        stored = set()
        now = self.end
        while missing:
            waiting = sorted(missing)
            for pos,i in enumerate(waiting):
                last = pos==len(waiting)-1
                ok, finish = self.path(now, self.air)
                now = finish
                if ok:
                    stored.add(i)
                self.stats['sent_rows'] += 1
                if last and not ok:
                    while not ok:
                        now += 120*S
                        self.stats['queries'] += 1
                        ok,now = self.path(now,ACK)
            ok,now = self.path(now+WRITE, ACK, reverse=True)
            while not ok:
                now += 120*S
                self.stats['queries'] += 1
                ok,now = self.path(now,ACK)
                if ok:
                    ok,now = self.path(now+WRITE,ACK,reverse=True)
            missing.difference_update(stored)
            self.stats['retries'] += len(missing)
        self.end = now

    def path(self, now, air, reverse=False):
        for pair in (reversed(self.edges) if reverse else self.edges):
            # Reserve a setup and delivery allowance around the RF burst.
            at,ok = pair[int(reverse)].send(now+40000)
            now = at+air+40000
            self.stats['radio_us'] += air
            self.stats['frames'] += 1
            if not ok:
                return False,now
        return True,now

    def copy(self, count, window=8):
        if count < 0 or not 1 <= window <= 8:
            raise ValueError('Bad copy length or window')
        while count:
            n = min(count,window,464//self.size if self.wifi else 8)
            if self.wifi:
                self.local(n)
            else:
                self.block(n)
            count -= n

    def snapshot(self, count, window):
        # Count one full opening manifest and one final seal as rows.
        # The received inactive copy stays ineligible until verified.
        self.copy(1)
        self.copy(count,window)
        self.copy(1)


def percentile(values,p=95):
    v=sorted(values)
    return v[ceil(len(v)*p/100)-1]


def trials(t):
    for link in LINKS:
        for size,n in ((REGISTRY,24),(REGISTRY,352),(REGISTRY,500),(REGISTRY,2048),
                       (REGISTRY,4096),(POLICY,64),(POLICY,511)):
            opts = [(8,10,3)]
            if n==2048 and link!='wifi':
                opts.extend(((1,10,3),(8,30,3),(8,10,15)))
            for window,gap,loss in opts:
                m = Mirror(t,link,size,gap,loss)
                m.snapshot(n,window)
                yield dict(seed=t['seed'],link=link,row_type='client' if size==REGISTRY else 'peer',
                           rows=n,window=window if not m.wifi else 464//size,
                           gap_s=gap if not m.wifi else 1,loss_pct=loss if not m.wifi else .1,
                           elapsed_s=round(m.end/S,3),air_s=round(m.stats['radio_us']/S,3),
                           **{k:m.stats[k] for k in ['frames','queries','retries','wifi_attempts']})


def edits(t):
    # Independent traces for ordinary writes, a single arrival during the
    # cut and 500 simultaneous changes. A bulk snapshot is NOT 500 live grants.
    rng = Random(500_000+t['seed'])
    daily = [(i*3600+rng.randrange(3600))*S for i in range(24)]
    for link in LINKS:
        for case,arrivals in [('daily',daily),
                              ('cut',[4500*S]),('burst',[0]*500)]:
            m = Mirror(t,link)
            delays=[]
            for at in arrivals:
                m.end = max(m.end,at)+WRITE
                m.copy(1)
                delays.append(m.end-at)
            yield dict(seed=t['seed'],link=link,case=case,edits=len(delays),
                       p50_s=round(percentile(delays,50)/S,3),p95_s=round(percentile(delays)/S,3),
                       max_s=round(max(delays)/S,3),air_s=round(m.stats['radio_us']/S,3),
                       done_by_1h=sum(d<=3600*S for d in delays),
                       done_by_24h=sum(d<=DAY for d in delays),
                       done_by_105m=sum(d<=6300*S for d in delays))


def save(path,items):
    with path.open('x',newline='') as out:
        for j,r in enumerate(items):
            if not j:
                writer = csv.DictWriter(out,[*r,'license'],lineterminator='\n')
                writer.writeheader()
            writer.writerow(dict(**r,license='CC BY 4.0, Jonathan Yantis'))


def summarize(rows):
    groups=defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in ['link',*FIELDS])].append(r)
    for key,arms in groups.items():
        assert sorted(r['seed'] for r in arms)==sorted(SEEDS)
        elapsed=[r['elapsed_s'] for r in arms]
        yield dict(zip(['link',*FIELDS],key)) | dict(runs=len(arms),
            median_s=percentile(elapsed,50),p95_s=percentile(elapsed),max_s=max(elapsed),
            mean_air_s=round(sum(r['air_s'] for r in arms)/len(arms),3),
            in_24h=sum(s<=86400 for s in elapsed))


def edit_summary(live):
    grouped = defaultdict(list)
    for row in live:
        grouped[row['link'],row['case']].append(row)
    for (link,case),rows in grouped.items():
        assert sorted(r['seed'] for r in rows)==sorted(SEEDS)
        def med(k):
            return percentile([r[k] for r in rows],50)
        yield dict(link=link,case=case,runs=len(rows),changes_per_run=rows[0]['edits'],
                   median_p50_s=med('p50_s'),median_p95_s=med('p95_s'),median_finish_delay_s=med('max_s'),
                   worst_s=max(r['max_s'] for r in rows),median_air_s=med('air_s'),
                   median_done_105m=med('done_by_105m'),median_done_24h=med('done_by_24h'))


def replay(source,target):
    refpath=r2.ROOT/'docs/loracell-outage-seeds.csv'
    with refpath.open(newline='') as f:
        baseline={r['seed']:r for r in csv.DictReader(f) if
                  (r['home'],r['level'],r['option'])==('home4','ten','hybrid')}
    with (source/'native.csv').open(newline='') as f:
        rows=list(csv.DictReader(f))
    assert sorted(int(r['seed']) for r in rows)==sorted(SEEDS)
    all_runs,live=[],[]
    for r in rows:
        assert all(baseline[r['seed']][k]==v for k,v in r.items() if k in baseline[r['seed']])
        t=json.loads((source/(r['seed']+'.json')).read_text())
        assert t['seed']==int(r['seed']) and len(t['wifi'])==int(r['wifi_gaps'])
        assert all(sorted(v)==v and len(v)==int(r['free_'+e]) for e,v in t['free'].items())
        assert int(r['site_peak_us'])+361*(parcel(48,48,48,48)[1]+ACK) <= 1800*S
        all_runs.extend(trials(t))
        live.extend(edits(t))
    target.mkdir()
    save(target/'repairs.csv',all_runs)
    save(target/'summary.csv',summarize(all_runs))
    save(target/'edits.csv',live)
    save(target/'edit-summary.csv',edit_summary(live))
    save(target/'layout.csv',store.sizes())
    save(target/'wear.csv',store.turnover())
    save(target/'crashes.csv',[*store.crashes(),*store.transfer_cases()])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('traces',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    if not __debug__:
        p.error('Enable assertions')
    replay(a.traces,a.output)
