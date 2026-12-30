#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Two PPS-backed cells. Bidirectional client receipts and three live streams over IP."""
import argparse
from collections import Counter, deque
from dataclasses import dataclass
import random

import qk_cell as q

GROUPS = (7, 7, 9)
MEMBERS = 32
EPOCHS = 480
LIFE = 10
COMMIT = q.charge(8, 232) - q.charge(8, 200)


class CellWindow:
    """Per-tower optional cell TX. The caller reserves all mandatory pages first."""
    def __init__(self, optional_us, groups, allocation):
        self.history = deque()
        self.used = self.peak = 0
        self.groups = groups
        self.total = optional_us
        self.limit = optional_us//groups if allocation == 'even' else optional_us

    def available(self):
        return min(self.limit, self.total-self.used)

    def commit(self, cost):
        assert 0 <= cost <= self.available()
        self.history.append(cost)
        self.used += cost
        self.peak = max(self.peak, self.used)
        if len(self.history) == self.groups:
            self.used -= self.history.popleft()


@dataclass
class Job:
    # One object per logical message. Retransmissions cannot create new deliveries.
    born: int
    dest: int
    due: int
    want: bool
    sf: int
    source_sf: int
    copies: int = 0
    received: bool = False
    returning: bool = False
    proved: bool = False
    feedback: int = 0
    done: bool = False


def arrivals(rate, rng):
    if not rate:
        return 0
    count = 0
    elapsed = rng.expovariate(rate/20)
    while elapsed < 1:
        count += 1
        elapsed += rng.expovariate(rate/20)
    return count


def deliver(job, t, heard, stats, delay):
    """An addressed DL. A duplicate may rearm feedback, never re-run the application."""
    job.due = t+3
    job.copies += 1
    stats['return_dl' if job.returning else 'message_dl'] += 1
    if not heard:
        return
    if job.returning:
        if not job.proved:
            stats['proved'] += 1
            delay.append(t-job.born)
            job.proved = True
        else:
            stats['duplicate_return'] += 1
    elif not job.received:
        stats['delivered'] += 1
        job.received = True
    else:
        stats['duplicate_data'] += 1
    job.feedback = 3 if job.want and not job.returning else 1


def uplink(job, t, heard, stats):
    """Model available reply lanes. Terminal link feedback requests no further receipt."""
    if job.feedback == 0:
        return
    job.feedback -= 1
    reply = job.want and not job.returning
    stats['proof_ul' if reply else 'terminal_echo'] += 1
    if heard:
        job.feedback = 0
        if reply:
            job.dest = 1-job.dest
            job.sf = job.source_sf
            job.returning = True
            job.due = t+1
            job.copies = 0
            stats['proof_custody'] += 1
        else:
            job.done = True


def trial(seed, rate, fraction, grants, period, size, priority, epochs=EPOCHS, sf_floor=5,
          best_effort=False, inbound=None, budget_us=q.EXTRA, commitment=COMMIT,
          reserve_us=10000, window=None):
    rng, link, radio = (random.Random(seed+n) for n in (0, 185, 6512))
    stats, delay = Counter(), []
    jobs, backlog = [], [0, 0]
    missing = [[0]*len(GROUPS) for _ in range(2)]
    ledgers = [CellWindow(**window) for _ in range(2)] if window else None
    def charge(sf, n):
        return q.rf(sf, n) + reserve_us
    everyone = (1 << MEMBERS)-1
    for t in range(epochs):
        jobs = [j for j in jobs if not j.done and t-j.born < LIFE]
        for d in range(2):
            available = min(budget_us, ledgers[d].available()) if ledgers else budget_us
            # Input is post-custody. At least one epoch to stage at the other cell.
            records = (inbound[d][t] if inbound is not None else
                       ((t, rng.random() < fraction) for _ in range(arrivals(rate, rng))))
            for born, need in records:
                stats['offered'] += 1
                stats['requested'] += int(need)
                jobs.append(Job(born, d, t+1, need, max(sf_floor, rng.choice((5, 7, 7))),
                                max(sf_floor, rng.choice((5, 7, 7)))))
            count = arrivals(grants, rng)
            stats['grants'] += count
            backlog[d] += count
            batch = min(5, backlog[d])
            while batch and charge(8, batch*48) > available:
                batch -= 1
            backlog[d] -= batch
            used = charge(8, batch*48) if batch else 0
            stats['grant_batches'] += int(batch > 0)
            stats['grant_wait_epochs'] += backlog[d]
            slots = 5
            # At most one group per epoch, with a signed page commitment.
            group = t % period if period else None
            due = period and group < len(GROUPS)
            if due:
                stats['updates'] += 1
                stats['subscriber_offers'] += MEMBERS
                group_cost = commitment + charge(GROUPS[group], size)
                heard = radio.random() < .98
                mask = sum(1 << i for i in range(MEMBERS) if radio.random() < .95*.94) if heard else 0
                previous = missing[d][group]
                missing[d][group] = everyone
            ready = [j for j in jobs if j.dest == d and j.due <= t and j.copies < 3]
            # Oldest transaction first. A return leg wins ties.
            ready.sort(key=lambda j: (j.born, not j.returning))
            if due:
                ready.insert(0 if priority else len(ready), None)
            for j in ready:
                if not slots:
                    break
                cost = group_cost if j is None else charge(j.sf, 48 if j.returning else 64)
                if used+cost > available:
                    continue
                slots -= 1
                used += cost
                if j is None:
                    copies = bin(mask).count('1')
                    stats['group_tx'] += 1
                    stats['subscriber_received'] += copies
                    stats['all_members'] += int(copies == MEMBERS)
                    if size == 56:  # One current and one previous 16 B sample.
                        stats['late_recovered'] += bin(previous & mask).count('1')
                    missing[d][group] = everyone ^ mask
                else:
                    deliver(j, t, link.random() < .95*.94, stats, delay)
                    if best_effort and not j.want:
                        j.done = True
                        j.feedback = 0
            assert used <= available
            if ledgers:
                ledgers[d].commit(used)
            stats['spent_us'] += used
            stats['peak_us'] = max(stats['peak_us'], used)
        # Receipt uplinks are after both control beats. No instant round trips.
        for j in jobs:
            if j.feedback:
                uplink(j, t, link.random() < .9, stats)
    stats['grant_open'] = sum(backlog)
    if ledgers:
        stats['window_peak_us'] = max(w.peak for w in ledgers)
    stats['subscriber_total'] = stats['subscriber_received'] + stats['late_recovered']
    assert stats['subscriber_total'] <= stats['subscriber_offers']
    stats['unresolved_open'] = sum(j.want and not j.proved and epochs-j.born < LIFE for j in jobs)
    stats['unresolved_expired'] = stats['requested']-stats['proved']-stats['unresolved_open']
    assert 0 <= stats['proved'] <= stats['proof_custody'] <= stats['requested']
    assert stats['proved'] <= stats['delivered'] <= stats['offered']
    assert stats['unresolved_expired'] >= 0
    return stats, delay


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seed', type=int, default=1710)
    p.add_argument('--trials', type=int, default=24)
    a = p.parse_args()
    if a.trials < 1:
        p.error('positive trials required')
    for rate in (10, 30, 50):
        for grants in (2, 20):
            for fraction in (0, .25, 1):
                for period, size, priority in [(0, 0, False), (3, 40, True), (3, 56, True),
                                               (3, 88, True), (3, 88, False), (6, 88, True),
                                               (6, 56, True)]:
                    total, delay, peak = Counter(), [], 0
                    for k in range(a.trials):
                        st, waits = trial(a.seed+k, rate, fraction, grants, period, size, priority)
                        peak = max(peak, st.pop('peak_us'))
                        total.update(st)
                        delay.extend(waits)
                    def pct(x, y):
                        return round(100*total[x]/total[y], 3) if total[y] else None
                    q.emit('delivery', seed=a.seed, trials=a.trials, epochs=EPOCHS,
                           rate=rate, grants=grants, fraction=fraction, period=period,
                           size=size, group_first=priority, counts=dict(total), peak_us=peak,
                           delivered=pct('delivered','offered'), proved=pct('proved','requested'),
                           p95=q.quantile(delay,.95), sent=pct('group_tx','updates'),
                           received=pct('subscriber_received','subscriber_offers'),
                           recovered=pct('subscriber_total','subscriber_offers'),
                           mean_ms=round(total['spent_us']/(2*a.trials*EPOCHS*1000), 3))


if __name__ == '__main__':
    main()
