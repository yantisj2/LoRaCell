#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation results CC BY 4.0.
"""Independent service sweeps. Retain the 5 s calendar, losses, control and return path."""
import argparse
from collections import Counter
import csv
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_windows as w
from loracell_muni_tak import Swift
from loracell_balanced import GRAPHS, SEEDS, policy

# The plan generator supports six-message conversations including blocked replies.
DM = ('event', 'ten', 'eleven', 'plus', 'fourteen', 'double', 'triple', 'quad')
SENSORS = ('416', '1248', '2816', '2816x2', '2816x3', '2816x4')


class Dedicated(w.Service):
    """Use the original control plane and suppress other offered applications."""
    def subscribers(self):
        super().subscribers()
        if self.roster == 2816:
            for seats in self.users:
                self.enrolled.update(seats)
        assert len(self.enrolled) == self.roster
        self.expected_samples = self.roster * 80 * self.batch
        self.scored_samples = self.expected_samples // 2

    def collected(self, reading, site, now):
        if self.destination=='access':
            self.router.forward(site,now,w.t.tr.SENSOR,now+180*w.S,(site,),reading)
        else:
            super().collected(reading,site,now)

    def install(self):
        super().install()
        applications(self)

    def prepare(self, beat):
        super().prepare(beat)
        readings(self, beat)


def applications(self):
    # A private response enters the queue only after its predecessor arrives.
    if self.batch:
        self.groups.clear()
        self.replies.clear()
    openers = {g[0] for g in self.groups}
    for tick, posts in self.traffic.items():
        self.traffic[tick] = [p for p in posts if p in openers]
    assert sum(map(len,self.traffic.values())) == len(openers)
    self.group_offer.clear()
    self.alarms.clear()
    self.urgent_posts.clear()


def readings(self, beat):
    if self.batch == 1 or beat not in w.t.b.ROWS:
        return
    now = self.tick*w.B
    for site, users in enumerate(self.primaries):
        for u in (self.zero[site], *users):
            if (u, now) not in self.issued:
                continue
            # Undo this beat's default offer before transmission. Messages
            # have no readings. A sensor uploads up to four time-stamped
            # readings from the preceding 180 s at its ordinary appointment.
            q = self.records[u]
            assert q.pop() == now
            if not self.batch:
                assert not q
                self.issued.remove((u, now))
                self.stats['samples'] -= 1
                continue
            for j in reversed(range(1, self.batch)):
                born = now - j*(180*w.S//self.batch)
                assert (u, born) not in self.issued and (not q or q[-1] < born)
                if len(q) == 3:  # reserve the fourth place for the current reading
                    q.popleft()
                    self.stats['sensor_overwritten'] += 1
                q.append(born)
                self.issued.add((u, born))
                self.stats['samples'] += 1
            q.append(now)


def fill(q, now, cut, c, normal=None):
    tr = w.t.tr
    # Try the last 24-byte slot after ordinary header compression. Never
    # append to retries or bypass a due priority record.
    seq = q.custody.seq
    packet = (normal or w.next_packet)(q,now,cut,c)
    if packet and q.custody.seq != seq:
        pending = q.queue[tr.SENSOR]
        if (packet.size == 192 and pending and pending[0][0]<=cut and pending[0][2]>now):
            packet.items.append(pending.popleft())
            q.n -= 1
            packet.size += tr.COST[tr.SENSOR]
            c['filled'] += 1
        assert packet.size == 24+sum(tr.COST[x[1]] for x in packet.items) <= 216
    return packet


def fixed(job):
    service, level, graph, seed, route = job
    original = w.pack
    def complete(q,now,cut,c):
        return fill(q,now,cut,c,normal=original)
    sensors = service == 'sensors'
    roster, _, multiplier = level.partition('x')
    batch = int(multiplier or 1) if sensors else 0
    roster = int(roster) if sensors else 416
    load = 'spread' if roster == 1248 else 'light' if sensors else level
    with patch.object(w, 'Service', Dedicated), patch.multiple(Dedicated, create=True,
            roster=roster, batch=batch, destination=route), patch.dict(w.LOAD, {load:'eighth' if sensors else level}), \
            patch.object(w,'pack',complete if route=='full' else original), \
            patch.object(w.shared, 'GroupCustody', Swift), policy('idle'):
        r = w.trial((load,'5',graph,seed))
    c = Counter(r['counts'])
    assert not (c['regional_wanted'] or c['urgent_n'] or c['alarm_n'] or c['tak_n'])
    assert (c['slots'], r['hours'], r['boards']) == (23040, 2, 28)
    assert c['samples'] == 40*roster*batch and (c['all_planned']==0) == sensors
    assert c['proof60'] <= c['all_verified'] <= c['all_delivered'] <= c['submitted'] <= c['all_planned']
    assert c['fresh'] <= c['landed'] <= c['samples']
    return dict(service=service,level=level,collector=route,graph=graph,seed=seed,hours=2,clients=roster,
                **{k:c[k] for k in ('all_planned','all_delivered','all_verified','proof60','dm10',
                                    'samples','landed','fresh','peak_us','tower_us','client_us','q_peak')})


def save(path, rows):
    with path.open('x', newline='') as f:
        for j,row in enumerate(rows):
            if j == 0:
                writer = csv.DictWriter(f, fieldnames=row, lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)
            f.flush()
            print(j+1, row['service'], row['level'], row['graph'], row['seed'], flush=True)


def cli():
    if not __debug__:
        raise SystemExit('Run with assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path,help='Fresh output directory')
    parser.add_argument('service', choices=('dm','sensors','atak'))
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--collector', choices=('default','full','access'), default='default',
                        help='Sensors only. Original route, eight readings/packet, or local collection')
    parser.add_argument('--levels', nargs='+')
    parser.add_argument('--seeds', nargs='+', type=int, default=SEEDS)
    a=parser.parse_args()
    options={'dm':DM, 'sensors':SENSORS, 'atak':ATAK}[a.service]
    if a.collector!='default' and a.service!='sensors':
        parser.error('collector options require sensors')
    levels=a.levels or options
    if (not set(levels) <= set(options) or a.workers<1 or
        any(len(x)!=len(set(x)) for x in (levels,a.seeds))):
        parser.error('Require distinct seeds, positive worker count and distinct levels from '+str(options))
    a.output.mkdir(parents=True)
    if a.service=='atak':
        jobs=mobile_jobs(a.output,levels,a.seeds)
    else:
        jobs=product([a.service],levels,GRAPHS,a.seeds,[a.collector])
    with Pool(a.workers) as pool:
        save(a.output/'trials.csv',pool.imap(mobile if a.service=='atak' else fixed,jobs))


# Additional addressed status messages per pack leader per minute. The
# original offer still includes check-ins, conversation chains, HELP/CANCEL,
# team points and the complete 48-client position and handover workload.
ATAK=('0','1','2','4','5','6','8','10','12','16')


def added_status(plans, rate):
    from loracell_moving import DESK, START, END, FIRST, S, CHAT
    from loracell_packs import Event
    events=list(plans)
    seq=max(e.id for e in events)
    assert FIRST == START-600*S
    for minute in range(FIRST, END, 60*S):
        for pack in range(6):
            for j in range(rate):
                # Uniformly stagger the leaders, maintaining millisecond resolution.
                t=minute+1000*((6*j+pack)*60000//(6*rate))
                seq+=1
                events.append(Event(seq,8*pack+1,DESK,t,CHAT,'Status OK','status',0))
    return events


def mobile_jobs(folder, levels, seeds):
    from loracell_pilot import build
    build(folder/'field8','field8')
    # Direct gateways do not use any municipal packet slots.
    (folder/'city').mkdir()
    for seed in seeds:
        (folder/'city'/f'city-{seed}.json').write_text('{"trace":"dedicated","slots":[]}\n')
    for level in levels:
        (folder/level).mkdir()
    return product([folder], levels, ('route','stress'), seeds)


def mobile(job):
    import loracell_moving as moving
    import json
    folder, level, scene, seed = job
    rate=int(level)
    class Extra(moving.Moving):
        expected_dm=816+720*rate

    original=moving.field.offers
    def offers(width, seed):
        return added_status(original(width,seed),rate)

    fields = ('dm_n','dm_got','dm_ack','dm_60','offers_fix','desk_fix','point_n','point60',
              'points','point180','site_hour_us','site_budget_ok')
    meta = dict(service='atak',level=level,graph=scene,seed=seed,hours=2,clients=48)
    try:
        with patch.object(moving.field,'offers',offers):
            moving.run((folder/level,2,scene,seed,'direct',True,False),engine=Extra)
    except ValueError as error:
        # Preserve the failed stress scenario. Partial counters would falsely
        # credit a shorter run with a full two-hour denominator.
        if str(error)!='rejected CoT':
            raise
        return dict(**meta,**dict.fromkeys(fields,''),messages='',tracking='',point_pass='',
                    joint=0,native_reject=1)
    r=json.loads((folder/level/f'direct-{scene}-2-{seed}.json').read_text())
    c=Counter(r['c'])
    assert r['city_trace']=='dedicated' and c['supplement']==0
    assert c['offers_fix']==25920 and c['points']==36 and c['dm_n']==Extra.expected_dm
    assert c['dm_60']<=c['dm_ack']<=c['dm_got']<=c['dm_sent']<=c['dm_n']-c['dm_blocked']
    msg,position,points=moving.w.passes(c)
    return dict(**meta,**{k:c[k] for k in fields},
                messages=int(msg),tracking=int(position),point_pass=int(points),
                joint=int(msg and position and points and c['site_budget_ok']),native_reject=0)


if __name__=='__main__':
    cli()
