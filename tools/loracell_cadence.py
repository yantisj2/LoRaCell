#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation tables CC BY 4.0.
"""Two SR venues. Compare access rounds within a ten-second QK-TDMA beat."""
import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from multiprocessing import Pool
from pathlib import Path
import random
import sys
from unittest.mock import patch

import loracell_site as site
from loracell_site import active, t, lc, tr, b, B, H, S, START, END

GUARD = 30000
DOWN = tr.rf(8, 108) + GUARD
RESULT = tr.rf(8, 100) + GUARD
RETURN = tr.rf(8, 48) + GUARD
COPY = tr.rf(9, 160) + GUARD


@dataclass(frozen=True)
class Plan:
    rounds: int
    slots: int
    repeat: bool = False
    attempts: int = 3
    profiles: tuple = ()
    fixed: bool = False
    echo: bool = False
    stage: int = 0
    awake: bool = False
    copy_block: float = 0

    def __post_init__(self):
        assert 0 <= self.rounds <= 9 and len(self.sf) == self.slots
        assert not self.fixed or (self.rounds in (6,9) and self.slots == 8)
        assert 0 <= self.copy_block <= 1

    @property
    def combined(self):
        return self.fixed and self.rounds == 9

    @property
    def sf(self):
        return self.profiles or (8,)*self.slots

    @property
    def width(self):
        return sum(tr.rf(sf,72)+GUARD for sf in self.sf) + (0 if self.fixed else RESULT) + self.stage

    def grant(self, role, history, winners, packed):
        if not self.fixed or role != 'SR':
            return active.grant(role, history, winners, packed)
        # Static assignment uses one status bit per position, in addition
        # to the existing header. Dense local ranks 0..23 are five bits.
        base = 111 + (self.rounds*self.slots + 7)//8
        for depth in range(4, -1, -1):
            names = winners + (sum(list(history)[-depth:]) if depth else 0)
            size = base + (5*names+7)//8
            if size <= 152:
                return size, depth
        raise ValueError('fixed grant overflow')


TWO = Plan(6, 8, True, profiles=(9,8,7,7,6,5,5,5), fixed=True, echo=True)
THREE = Plan(9, 8, True, profiles=(9,7,7,6,6,5,5,5), fixed=True, echo=True)
PLANS = {
    'reference': Plan(0, 0),
    'three': Plan(3, 8),
    'six': Plan(6, 4),
    'eight': Plan(8, 3),
    'wide': Plan(6, 5),
    'six-copy': Plan(6, 4, True),
    'mixed-echo': Plan(6, 6, True, profiles=(8,8,7,7,7,6), echo=True),
    'simple-echo': replace(TWO, repeat=False),
    'range': replace(TWO, echo=False),
    'range-echo': TWO,
    'triple-single': replace(THREE, repeat=False, stage=6000),
    'triple-plain': replace(THREE, echo=False, stage=6000),
    'triple': THREE,
    'triple-stage': replace(THREE, stage=6000),
    'triple8': replace(THREE, profiles=(8,8,7,7,6,5,5,5)),
    'triple-awake': replace(THREE, awake=True),
    'triple-correlated': replace(THREE, copy_block=.5),
}


def program(plan, original, start):
    """Compile a static access template. The two venues have no feeder turns."""
    body = []
    trunks = []
    sensors = []
    protected = {}
    for e in original:
        k, r, _, n, w = e
        if k in ('S', 'P', 'F') and r == 'SR':
            sensors.append((k, r, n, w))
        if k == 'R':
            if r[0] == 9:
                trunks.append(e)
            elif r[0] == 7:
                assert not r[1]
            elif r[1] == 'SR' and r[0] in ('map', 'rescue'):
                protected[r[0], r[2]] = (k, r, n, w)
    assert len(protected) == 4 and len(sensors) in (2, 3)
    if plan.repeat:
        body.append(('R', ('copy', 'SR', 0), 1, COPY))
    waves = {j * 9 // plan.rounds for j in range(plan.rounds)}
    for j in range(9):
        if j in waves:
            body.append(('R', ('access', 'SR', j), 1, plan.width))
        body.append(('R', ('local-d', 'SR', j), 1, DOWN))
        for pos in (2*j, 2*j+1):
            if plan.combined and pos not in (14,15):
                continue
            body.append(('R', ('return', 'SR', pos), 1, RETURN))
        if j == 2:
            body.extend([protected['map', 0], protected['rescue', 0]])
        if j == 3:
            body.extend(sensors[:-1])
        if j == 5:
            body.extend([sensors[-1], protected['rescue', 1]])
        if j == 7:
            body.append(protected['rescue', 2])
    end = 9700000
    slack = end - start - sum(n*w for _, _, n, w in body)
    assert slack >= 0, (plan, slack)
    # Spread spare time between cycles. A final DL can still serve the last UL.
    events = list(trunks)
    at = start
    for k, r, n, w in body:
        events.append((k, r, at, n, w))
        at += n*w
        if k == 'R' and r[0] == 'local-d':
            at += slack // 9
    assert at <= end
    return sorted(events, key=lambda e: e[2])


class Cadence(active.Trial):
    def configure_rounds(self, plan):
        self.cadence = plan
        self.compiled = {}
        self.costs = Counter()
        self.dice_slots = random.Random(self.a.seed + 11645)
        self.dice_maps = random.Random(self.a.seed + 11646)
        self.blocked_copy = random.Random(self.a.seed + 11647)
        self.first_attempt = {}
        if plan.awake:
            self.always = self.enrolled.copy()
        if plan.fixed:
            self.owners = []
            for people in self.talkers:
                assert len(people) == 3 * plan.slots
                users = sorted(people, key=lambda u: (self.radio.estimate[u],u))
                self.owners.append([users[j::3] for j in range(3)])
        return self

    def prepare(self, beat):
        if self.cadence.combined:
            assert not any(self.returns.values())
            self.reserved.clear()
        super().prepare(beat)
        if not self.cadence.rounds:
            return
        if beat not in self.compiled:
            events = program(self.cadence, self.events, self.frame['start_us'])
            assert t.check(self.test, events)
            self.compiled[beat] = events
        self.events = self.compiled[beat]
        self.dl_pos = {('SR', at): r[2] for k, r, at, n, w in self.events
                       if k == 'R' and r[0] == 'local-d'}
        self.tried.clear()
        self.round_count = Counter()
        self.attempted = {}
        self.wave_no = 0
        self.dual.clear()
        for leases in self.allocated.values():
            leases.clear()
        if self.cadence.repeat:
            self.repeat_grant(self.sites['SR'], self.enrolled)
        if self.cadence.fixed:
            # Clients have dedicated retries. Keep the scheduled SF fallback
            # for weak sensors and leave shared fallback free of chat.
            for i in self.sites['SR']:
                self.rescue[i] = [u for u in self.rescue[i] if u in self.primary]

    def repeat_grant(self, sites, eligible):
        # A second transmission of this exact grant. Evaluate only after
        # the ordinary grant, with the same timing and context restrictions.
        for i in sites:
            cost = tr.rf(9,self.sizes[i]) if self.tick % 6 else COPY - GUARD
            assert cost+GUARD <= COPY
            self.tx(i, cost, 'mgmt')
            self.costs['repeat_us'] += cost
        for u in sorted(self.check & eligible):
            if (self.hears(u) or u in self.forced or self.radio.no_timing[u] == self.tick
                    or self.cached[u] != self.home[u]):
                continue
            self.costs['listens'] += 1
            if self.cadence.copy_block and self.blocked_copy.random() < self.cadence.copy_block:
                continue
            if self.dice_maps.random() >= self.a.control_loss and self.radio.pass_rf(u, 9, False):
                self.heard[u] = True
                if self.radio.tier[u] == 'weak':
                    self.online.add(u)
                self.costs['recovered'] += 1

    def upload(self, u, *args, **opts):
        if self.cadence.fixed and opts.get('primary'):
            opts['sensor_only'] = True
        return super().upload(u, *args, **opts)

    def return_limit(self, role):
        return 18 if role == 'SR' else super().return_limit(role)

    def trunk(self, role, start, width):
        if role[0] == 'copy':
            return  # charged before gaps() above
        if role[0] == 'access':
            return self.access_round(start, width)
        if self.cadence.rounds and role[0] == 'local-d':
            for i in self.sites['SR']:
                if self.dl[i] or self.scheduled[i] or self.robust_dl[i]:
                    tick, offset = divmod(start, site.QUANTUM)
                    center = site.channel(i, tick, offset + width > site.QUANTUM)
                    self.send_down(i, start, width, center)
            return
        return super().trunk(role, start, width)

    def access_round(self, start, width):
        plan = self.cadence
        assert width == plan.width
        self.wave_no += 1
        if plan.fixed:
            return self.assigned(start, plan)
        for i in self.sites['SR']:
            claims = defaultdict(list)
            for u in sorted(self.pending[i]):
                if (u in self.tried or u in self.primary or u in self.fallback
                        or self.retry[u] > self.tick or not self.clean(u)):
                    continue
                fifo = self.source[u]
                if not (fifo and fifo[0].born <= start or self.request[i].get(u)):
                    continue
                if self.hears(u):
                    choices = plan.slots
                    if plan.profiles:
                        margin = self.radio.estimate[u]
                        choices = 2 if margin < 6 else 5 if margin < 10 else 6
                    claims[self.dice_slots.randrange(choices)].append(u)
            if not claims:
                continue
            attempts = {}
            at = start
            for pos, sf in enumerate(plan.sf):
                duration = tr.rf(sf,72)+GUARD
                users = claims.get(pos, ())
                for u in users:
                    self.round_count[u] += 1
                    self.tried.add(u)
                    self.upload(u, at, duration, express_sf=sf, collision=len(users)>1)
                    attempts[u] = self.decoded
                at += duration
            # An authenticated map of decoded slots. No endpoint receipt
            # credit. A failed sender can retry only on a decoded negative.
            self.tx(i, RESULT-GUARD, 'mgmt')
            self.costs['feedback_us'] += RESULT-GUARD
            self.costs['attempts'] += len(attempts)
            for u, ok in attempts.items():
                if (self.round_count[u] < plan.attempts and
                        self.dice_maps.random() >= self.a.control_loss and
                        self.radio.pass_rf(u, 8, False) and not ok):
                    self.tried.discard(u)
                    self.retry[u] = self.tick

    def assigned(self, start, plan):
        """Each client owns one rank in one of three rotating groups.

        Use the existing next-grant ledger for leased posts. A fresh post
        outranks a blind retry. The acceptance flag is tower-side deduplication
        only and cannot change the client's decision to transmit a copy.
        """
        for i, groups in enumerate(self.owners):
            at = start
            for u, sf in zip(groups[(self.wave_no-1)%3], plan.sf):
                width = tr.rf(sf,72) + GUARD
                fifo = self.source[u]
                if (self.clean(u) or u in self.replays) and self.hears(u):
                    if (fifo and fifo[0].born <= at) or u in self.replays:
                        self.audit(u)
                        if fifo and fifo[0].born <= at:
                            batch = [[fifo.popleft()], False]
                            self.held[u].append(batch)
                            self.replays[u] = batch
                        else:
                            batch = self.replays.pop(u)
                            self.costs['blind'] += 1
                        before = self.stats['client_us']
                        self.sent.add(u)
                        gaps = self.assigned_gaps(i,u)
                        airtime = tr.rf(sf,64+8*bool(gaps))
                        assert airtime+GUARD<=width
                        self.stats['client_us'] += airtime
                        self.costs['attempts'] += 1
                        if not self.ul_ok(u,sf):
                            self.stats['uplink_loss'] += 1
                        else:
                            if not batch[1]:
                                batch[1] = True
                                self.accept_posts(u,batch[0],True,at,width)
                            for job in gaps:
                                self.feedback[i].pop(job,None)
                                job.requested=True
                                self.enqueue_dl(job,at+width,2)
                            if gaps:
                                self.request[i][u].difference_update(gaps)
                        self.record(u,'leased',before,False)
                    elif self.request[i].get(u):
                        self.upload(u, at, width, express_sf=sf, leased=True)
                at += width

    def assigned_gaps(self,i,u):
        return ()

    def receive_down(self, d, pri, now, *args):
        self.first_attempt.setdefault(d.post, now)
        pos = self.position
        super().receive_down(d, pri, now, *args)
        if self.cadence.combined:
            # A newly generated receipt uses a whole ordinary uplink.
            # Restore it to the sender queue in birth order.
            ack = self.returns['SR',pos].pop(d.site, None)
            if ack is not None:
                assert self.originals[ack] is d.post
                fifo = self.source[ack.sender]
                fifo.insert(next((j for j,p in enumerate(fifo) if p.born>ack.born),len(fifo)),ack)
                self.pending[d.site].add(ack.sender)

    def extra_copy(self, d):
        if (self.cadence.echo and d.post.topic in lc.sb.PRIVATE and
                d.post not in self.originals and d.copies == 1 and
                not d.cold and not getattr(d, 'optional', False)):
            self.enqueue_dl(d, d.last+1, 1)
            return True
        return super().extra_copy(d)


def measure(m):
    c = site.score(m)
    c.update(m.costs)
    for group in m.groups:
        if not START <= group[0].born < END:
            continue
        close = group[0].born + H
        for j, p in enumerate(group):
            dst = next(iter(p.targets))
            v = p.targets[dst][0]
            if m.home[p.sender] % 2 != dst % 2:
                continue
            sent = p in m.generated and p.born < close
            end = m.done.get(p.serial, close) if sent else close
            proof = m.receipts.get(p)
            ack = m.done.get(proof.serial, close) if proof else close
            up = m.ups.get(p, close)
            attempt = m.first_attempt.get(p, close)
            if end < close:
                assert p.born < up <= p.at_cell < attempt <= end < ack
            if ack < close:
                assert end < ack and proof.heard == {p.sender}
            weak = 'weak' in (m.radio.tier[p.sender], m.radio.tier[v])
            for tag in ('weak' if weak else 'other', 'reply' if j else 'open'):
                c['venue_'+tag+'_n'] += 1
                c['venue_'+tag+'_ten'] += end < close and end-p.born <= B
            c['up10'] += up < close and up-p.born <= B
            c['sent10'] += attempt < close and attempt-p.born <= B
            c['ack60'] += ack < close and ack-p.born <= 6*B
            if end < close:
                c['decisec_'+str((end-p.born+99999)//100000)] += 1
    assert c['area_ten'] <= c['sent10'] <= c['up10'] <= c['area_n']
    assert c['venue_reply_ten'] + c['venue_open_ten'] == c['area_ten']
    assert c['venue_weak_ten'] + c['venue_other_ten'] == c['area_ten']
    assert c['area_n'] == c['venue_reply_n'] + c['venue_open_n']
    c['trimmed'] = m.audit_counts['SR']['trimmed']
    return c


def trial(cfg, plan, seed, beats=None):
    site.certify(cfg.cells, cfg.lanes, cfg.pairs)
    with site.venue(cfg):
        run = active.Run('sync' if plan.rounds else 'busy2', 'event', 'split', cfg.graph)
        with t.model(run.case()), patch.object(lc, 'timetable', lambda _, s, k: site.calendar(cfg,run,s,k)), \
                patch.object(active, 'Trial', Cadence):
            m = active.build(run, seed).configure_rounds(plan)
            assert m.guard == GUARD and m.radio.margin == m.radio.rx == 0 and m.period == 6
            if beats:
                m.stop = m.first + beats
            with patch.object(lc.frame.packed, 'grant_size', plan.grant):
                m.run().summary()
            lc.audit(m)
            if beats:
                return m
            assert m.stats['samples'] == len(m.issued) == len(m.enrolled)*80
            assert len(m.landed) == m.stats['sensor_core']
            return measure(m)


def quantile(c, pct):
    # Upper edge of a 100 ms bin. Misses remain in the denominator.
    target = (c['area_n'] * pct + 99)//100
    for key in sorted(int(k[8:]) for k in c if k.startswith('decisec_')):
        target -= c['decisec_'+str(key)]
        if target <= 0:
            return key / 10
    return None


def report(cfg, name, seeds, runs):
    c = sum(runs, Counter())
    hours = len(runs) * 2
    row = dict(plan=name, cells=cfg.cells, lanes=cfg.lanes, pairs=cfg.pairs,
               clients=2*cfg.clients, target_h=2*cfg.rate, hours=hours,
               seeds=' '.join(map(str,seeds)))
    for den, keys in (
        ('area_n','up10 sent10 area_ten area_ok area_proof ack60'),
        ('same_n','same_ten'), ('lan_n','lan_ten'),
        ('venue_open_n','venue_open_ten'), ('venue_reply_n','venue_reply_ten'),
        ('venue_weak_n','venue_weak_ten'), ('venue_other_n','venue_other_ten'),
        ('bridge_n','bridge_ten bridge_proof lag_across_proof60'),
        ('all_planned','all_delivered all_verified lag_all_proof60'),
        ('dialogs','return6'), ('regional_wanted','regional60 regional_heard'),
        ('samples','fresh landed'), ('urgent_n','urgent_verified'), ('alarm_n','alarm_done')):
        row[den] = c[den]
        for key in keys.split():
            assert 0 <= c[key] <= c[den]
            row[key] = c[key]
            row[key+'_pct'] = b.pct(c[key],c[den])
    for pct in (50,90,95,98):
        row['area_p%d_s'%pct] = quantile(c,pct)
    for key in ('all_planned','all_verified','bridge_proof','area_ten'):
        row[key+'_h'] = round(c[key]/hours,4)
    # Protocol costs over all four hours, not just the scored opener cohort.
    for key in ('ctrl','down','client','repeat','feedback'):
        row[key+'_s_cell_h'] = round(c[key+'_us']/(2*hours*2*cfg.cells*S),3)
    row['peak_site_s'] = round(max(x['peak'] for x in runs)/S,3)
    for key in ('collisions','overflow','retry','trimmed','post_drops','receipt_drops','listens','recovered','blind'):
        row[key] = c[key]
    row['license'] = 'CC BY 4.0, Jonathan Yantis'
    return row


def job(args):
    cfg, name, seed = args
    return trial(cfg, PLANS[name], seed)


def study():
    main = site.Setup(4,3)
    for name in PLANS:
        yield main, name, lc.SEEDS
    for lanes, pairs, rate, seeds in (
            (1,3,4800,lc.SEEDS), (1,6,4800,lc.SEEDS),
            (3,1,6000,lc.SEEDS), (1,6,6000,lc.SEEDS),
            (3,1,4800,tuple(range(49101,49109)))):
        for name in ('reference','triple'):
            yield site.Setup(4,lanes,pairs,rate=rate), name, seeds


def rows(configs, results, singles):
    offered = {}
    for cfg, name, seeds in configs:
        group = []
        for seed in seeds:
            c = next(results)
            cohort = tuple(c[k] for k in ('area_n','same_n','bridge_n','venue_weak_n','samples',
                                           'regional_wanted','urgent_n','alarm_n'))
            assert offered.setdefault((cfg.clients,cfg.rate,seed),cohort) == cohort
            group.append(c)
            singles.append(report(cfg,name,[seed],[c]))
        yield report(cfg,name,seeds,group)


def write(file, rows):
    writer = None
    for row in rows:
        if writer is None:
            writer = csv.DictWriter(file,fieldnames=list(row))
            writer.writeheader()
        writer.writerow(row)
        file.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--per-seed',type=Path)
    parser.add_argument('--study',action='store_true',help='run the full comparison and holdout')
    parser.add_argument('--seeds',type=int,nargs='+')
    parser.add_argument('--plans',nargs='+',choices=PLANS)
    parser.add_argument('--lanes',type=int,choices=range(1,5))
    parser.add_argument('--pairs',type=int,choices=range(1,7))
    parser.add_argument('--rate',type=int,help='ordinary DMs/hour per site, positive multiple of 30')
    args = parser.parse_args()
    seeds = args.seeds or lc.SEEDS
    if not __debug__ or args.workers < 1 or len(set(seeds)) != len(seeds):
        parser.error('use assertions, distinct seeds and positive worker count')
    if args.study:
        if any(x is not None for x in (args.seeds,args.plans,args.lanes,args.pairs,args.rate)):
            parser.error('use --study alone or specify a custom comparison')
        configs = list(study())
    else:
        if args.rate is not None and (args.rate<=0 or args.rate%30):
            parser.error('rate must be a positive multiple of 30')
        cfg = site.Setup(4,args.lanes or 3,args.pairs or 1,rate=args.rate or 4800)
        configs = [(cfg,n,seeds) for n in args.plans or ('reference','triple')]
    jobs = [(cfg,n,s) for cfg,n,group in configs for s in group]
    singles = []
    if args.workers == 1:
        write(sys.stdout,rows(configs,map(job,jobs),singles))
    else:
        with Pool(args.workers,maxtasksperchild=6) as pool:
            write(sys.stdout,rows(configs,pool.imap(job,jobs),singles))
    if args.per_seed:
        with args.per_seed.open('w',newline='') as f:
            write(f,singles)


if __name__ == '__main__':
    main()
