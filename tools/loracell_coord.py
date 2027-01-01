#!/usr/bin/env python3
# Copyright (c) 2027 Jonathan Yantis. MIT. Simulation tables CC BY 4.0.
"""Test shared-site receive protection and sensor redundancy on two native extensions."""

import argparse
from collections import Counter, defaultdict, deque
from dataclasses import replace
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_compat_primary as primary
import loracell_region1_upgrade as expansion
from loracell_compat_primary import SERVICE, S, START, END, STOP, base

# One native branch on each side. All times in microseconds.
STEP = 410000
RF_LIMIT = base.rf(9, 216)
assert RF_LIMIT + base.GUARD <= STEP


CAP = {
    d: max(n for n in range(24, 217) if base.rf(9, n) + d + base.GUARD <= STEP)
    for d in range(0, 225001, 25000)
}


def calendar(boards, start, stop):
    """Align co-located radio directions. The two-board site already yields its trunk."""
    for s in expansion.branches(boards, 2, start, stop):
        if boards > 2 and s.extra == 2:
            if s.src == 3:
                s = replace(s, at=s.at + STEP)
            elif s.src == 1:
                s = replace(s, at=s.at - STEP)
        if s.at < stop:
            yield s


def protected(boards):
    intervals = defaultdict(set)
    for slot in calendar(boards, 0, SERVICE):
        if slot.dst < 2:
            intervals[slot.dst].add((slot.at, slot.at + STEP - base.GUARD))
    return {x: sorted(v) for x, v in intervals.items()}


def free_time(windows, now, us):
    """Only use the published receive calendar. A silent RX turn is still protected."""
    start = now
    for _ in range(3):
        origin = start // SERVICE * SERVICE
        for lo, hi in windows:
            if start < origin + hi and start + us > origin + lo:
                start = origin + hi
        if start + us <= origin + SERVICE + windows[0][0]:
            return start
        start = origin + SERVICE + windows[0][1]
    raise ValueError("No supported transmit interval")


class Edge(primary.Edge):
    """Two legacy radios, each co-located with one or more LoRaCell boards."""

    def __init__(self, *args, policy):
        super().__init__(*args)
        self.coord = policy not in ("isolated", "strict")
        self.mix = policy not in ("isolated", "strict", "align")
        self.flexgrant = policy in ("protect", "control", "three", "link", "limited", "link3", "patient")
        self.feedback = policy in ("link", "limited", "link3", "patient")
        self.pending = set()
        self.reverse = defaultdict(deque)
        self.limited = policy == "limited"
        self.feedback_interval = (3 if policy == "patient" else 1) * SERVICE
        self.yield_busy = policy == "yield"
        self.wait = 150000 if self.flexgrant else 0
        self.repeats = {
            "yield": 2,
            "protect": 2,
            "three": 3,
            "limited": 2,
            "link": 2,
            "link3": 3,
            "patient": 3,
        }.get(policy, 1)
        self.sent = Counter()
        self.recent = defaultdict(dict)
        self.board_until = Counter()

    def setup(self, n, boards, *args):
        self.windows = protected(boards)
        super().setup(n, boards, *args)

    def access_window(self, n):
        # Both user populations are at the extensions. Still send all four site grants.
        for x in range(n + 2):
            if (self.now - self.begin) % primary.B == 0:
                self.at(self.now + (STEP if self.coord and x == 0 else 0), self.grant, x)
            if x >= 2:
                for i in range(6):
                    self.at(
                        self.now + 350000 + i * 70000, self.client_turn, x, "up" if i % 2 == 0 else "down"
                    )

    def grant(self, x, delay=0):
        # The fixed gateway has no native access clients in this topology.
        # Its grant can start later in its own window, with no extra turns.
        if (
            self.flexgrant
            and x < 2
            and delay < 125000
            and self.busy[x] > self.now
            and self.last_gateway[x] <= self.now
        ):
            self.at(self.now + 25000, self.grant, x, delay + 25000)
            return
        us = base.rf(9, 160)
        assert delay + us + base.GUARD <= STEP
        if delay:
            self.c["delayed_grant"] += 1
        self.book(base.Slot(self.now - delay, x, x, 0, False, 2), us, True)
        self.c["grant_us"] += us

    def book(self, s, us, access=False):
        access = access or s.extra == 2
        b = 0 if access or self.boards == 2 else 1 + int(s.extra)
        assert self.board_until[s.src, b] <= s.at
        self.board_until[s.src, b] = self.now + us + base.GUARD
        super().book(s, us, access)
        if self.now > s.at:
            # A late start keeps its original hopping center and is billed
            # to the original slot. Occupancy lasts through actual RF end.
            self.radio_blocked[s.src] = max(self.radio_blocked[s.src], self.now + us)
            self.in_use[primary.center(s, self.order)] = self.now + us
        if s.src < 2:
            self.c["gateway_tx_us"] += us

    def air_send(self, src, targets, n, handler, args, limit, ready=None):
        # CAD, expiry and the original handset timers stay live. No control
        # over the instant a remote legacy handset starts transmitting.
        if (
            self.coord
            and src in self.gateways
            and ready is not None
            and self.now < limit
            and self.busy[src] <= self.now
        ):
            at = free_time(self.windows[src], self.now, base.mesh.air(self.mode, n))
            if at > self.now:
                self.c["defer"] += 1
                self.at(min(at, limit), self.air_send, src, targets, n, handler, args, limit, ready)
                return
        super().air_send(src, targets, n, handler, args, limit, ready)

    def take(self, lane, at, limit):
        # Start the repeat timer only after a real transmission. A second
        # copy cannot share the first copy's physical parcel.
        items = super().take(lane, at, limit)
        if self.repeats > 1:
            for p, path, ack in items:
                if p.kind != "sample":
                    continue
                key = p.serial, lane
                self.sent[key] += 1
                if self.sent[key] < self.repeats:
                    due = self.now + SERVICE - 50000
                    if self.feedback and lane[0] == "core" and lane[1] < 2:
                        # Only the two gateway transmitters benefit. No new
                        # confirmation at the client or change to legacy ARQ.
                        self.pending.add((p.serial, lane[1], lane[2]))
                        self.at(self.now + self.feedback_interval - 50000, self.check_link, p, path, lane)
                    else:
                        self.at(due, self.put, p, path, ack, lane[0], due)
                else:
                    del self.sent[key]
        return items

    def check_link(self, p, path, lane):
        k = p.serial, lane[1], lane[2]
        if k not in self.pending:
            self.c["avoided"] += 1
            self.sent.pop((p.serial, lane), None)
        else:
            self.pending.remove(k)
            self.put(p, path, False, "core", self.now)

    def arrive(self, p, path, ack, rx_start):
        # Deduplication after radio reception AND Wi-Fi transfer. The
        # sender learns of success only through explicit link feedback.
        # A sensor report never generates an application receipt.
        if self.rng.random() < base.WIFI_LOSS:
            self.c["native_wifi_loss"] += 1
            return
        if p.kind == "sample" and self.repeats > 1:
            prev = len(p.path) - len(path) - 1
            if self.feedback and prev >= 0 and p.path[prev] < 2:
                response = self.reverse[path[0], p.path[prev]]
                if len(response) < 192:
                    response.append(
                        (self.now + base.WIFI_US, self.now + self.feedback_interval - 400000, p.serial)
                    )
                else:
                    self.c["feedback_drop"] += 1
            seen = self.recent[path[0]]
            while seen and next(iter(seen.values())) <= self.now:
                seen.pop(next(iter(seen)))
            if p.serial in seen:
                self.c["suppressed"] += 1
                return
            if len(seen) >= 192:
                seen.pop(next(iter(seen)))
                self.c["evict"] += 1
            seen[p.serial] = self.now + 180 * S
            self.c["seen_peak"] = max(len(seen), self.c["seen_peak"])
        self.put(p, path, ack, "down" if len(path) == 1 else "core", self.now + base.WIFI_US)

    def core_turn(self, s):
        # A receiver listens for the entire turn. Sample local RX busy every
        # 25 ms and reduce the permitted payload when the start is delayed.
        if self.wait and s.src < 2 and self.busy[s.src] > self.now and self.last_gateway[s.src] <= self.now:
            if self.now - s.at < (225000 if self.flexgrant and s.dst >= 2 else self.wait):
                self.at(self.now + 25000, self.core_turn, s)
                return
        delay = self.now - s.at
        if delay:
            s = replace(s, capacity=CAP[delay])

        # One SF9 parcel. The six-byte legacy labels and their existing
        # expiry, queue, ID, route and best-effort policy stay unchanged.
        if (
            self.yield_busy
            and s.src < 2
            and self.busy[s.src] > self.now
            and self.last_gateway[s.src] <= self.now
        ):
            self.c["yielded"] += 1
            return
        native = self.take(("core", s.src, s.dst), s.at - 40000, (s.capacity - 24) // 48)
        size = 24 + 48 * len(native)
        records = []
        q = self.queued.get((s.src, s.dst))
        if not native or self.mix:
            while q:
                ready, expiry, raw, p, ack, tag = q[0]
                if expiry < self.now + base.WIDTH:
                    self.c["expired"] += 1
                    q.popleft()
                    continue
                if ready > s.at - 40000 or size + raw + base.LABEL > s.capacity:
                    break
                q.popleft()
                key = p.key, ack, s.src, s.dst
                assert key not in self.sent_once
                self.sent_once.add(key)
                self.c["hop_copies"] += 1
                self.c["label_bytes"] += len(tag)
                self.c["wire_bytes"] += raw + len(tag)
                records.append((p, ack, expiry, tag))
                size += raw + len(tag)
        # Append compact, reverse-link reception IDs only in spare bytes.
        # A branch may send feedback alone from its own radio. A gateway
        # must already have a transmission, even if feedback will expire.
        feedback = []
        if self.feedback:
            q = self.reverse[s.src, s.dst]
            while q and q[0][1] < self.now:
                q.popleft()
            # A leaf can wait for traffic until the last scheduled opportunity.
            final_chance = q and q[0][1] - self.now < SERVICE
            if native or records or (s.src >= 2 and not self.limited and final_chance):
                while q and q[0][0] <= s.at - 40000 and size + 3 + (not feedback) <= s.capacity:
                    size += 3 + (not feedback)
                    feedback.append(q.popleft()[2])
                    self.c["link_ids"] += 1
        if not native and not records and not feedback:
            return
        us = base.rf(9, size)
        assert us + base.GUARD <= STEP and size <= 216
        self.book(s, us)
        if delay:
            assert us + delay + base.GUARD <= STEP
            self.c["delayed"] += 1
        self.longest = max(self.longest, us)
        legacy_size = 24 + sum(base.length(self.mode, p, ack, 1) + len(tag) for p, ack, _, tag in records)
        assert legacy_size + 48 * len(native) + 3 * len(feedback) + bool(feedback) == size
        self.c["native_core_us"] += us if not records else us - base.rf(9, legacy_size)
        self.c["tunnel_us"] += base.rf(9, legacy_size) if records else 0
        self.c["co_packed"] += int(bool(records and native))
        self.c["frames"] += 1
        if native or feedback:
            self.c["feedback_only"] += int(not native and not records)
        if s.src < 2:
            self.c["gateway_samples"] += sum(p.kind == "sample" for p, _, _ in native)
        # One draw for the whole physical packet. No knowledge of the future
        # local TX schedule. Check for TX overlap at the actual end of RX.
        loss = (self.rng if native else self.core).random() < 0.03
        decoded = []
        self.at(self.now + us, self.frame_end, s, native, records, loss, self.now, feedback, decoded)
        if records:
            # Reserve the original dispatch order even when parallel trunk
            # radios send different packet lengths in the same slot.
            self.at(max(s.at + RF_LIMIT, self.now + us), self.dispatch, s, decoded)

    def frame_end(self, s, native, records, loss, begin, feedback, decoded):
        busy = self.last_gateway[s.dst] > begin or self.radio_blocked[s.dst] > begin
        if self.desense and busy:
            self.c["lc_blocked"] += 1
            self.c["tunnel_blank"] += len(records)
            self.c["native_blank"] += len(native)
        elif not loss:
            for serial in feedback:
                if self.rng.random() >= base.WIFI_LOSS:
                    self.at(self.now + base.WIFI_US, self.pending.discard, (serial, s.dst, s.src))
            for p, path, ack in native:
                self.arrive(p, path[1:], ack, s.at)
            decoded.extend(records)
            return
        self.c["link_lost"] += len(records)

    def dispatch(self, s, records):
        for record in records:
            self.receive(s.src, s.dst, *record)

    def summary(self):
        result = super().summary()
        if self.coord:
            assert not self.c["lc_blocked"]
        for k in "tunnel_blank native_blank defer edge_expired yielded delayed delayed_grant gateway_samples feedback_only avoided feedback_drop link_ids frames co_packed evict seen_peak suppressed gateway_tx_us".split():
            result[k] = self.c[k]
        for x in (2, 3):
            batch = [
                p for p in self.traffic if p.kind == "sample" and p.path[0] == x and START <= p.born < END
            ]
            result[f"from{x}"] = len(batch)
            result[f"got{x}"] = sum(self.got.get(p, STOP) - p.born <= 180 * S for p in batch)
        return result


ADOPTED_POLICY = "link3"
POLICIES = (
    "isolated",
    "strict",
    "align",
    "control",
    "protect",
    "three",
    "link",
    "link3",
    "patient",
    "limited",
    "yield",
)


def trial(job):
    protocol, boards, load, seed, copies, policy = job
    assert policy in POLICIES

    def layout(n, boards, start, stop):
        return (
            expansion.branches(boards, 2, start, stop)
            if policy in ("isolated", "strict")
            else calendar(boards, start, stop)
        )

    def offers(n, legacy, seed, start, end, stop):
        return expansion.extended(legacy, seed, start, end, stop, 2, copies)

    def factory(*args):
        return Edge(*args, policy=policy)

    with (
        patch.object(primary, "Edge", factory),
        patch.object(primary, "offers", offers),
        patch.object(primary, "backbone", layout),
    ):
        r = primary.trial((2, protocol, boards, load, seed, policy != "isolated"))
    r.update(copies=copies, policy=policy)
    if policy == "isolated":
        r.update(legacy_blocked=0, native_blocked=0)
    return r


def validate(rows):
    inputs = {}
    used = set()
    for r in rows:
        key = (r["protocol"], r["load"], r["copies"], r["seed"])
        assert (*key, r["boards"], r["policy"]) not in used
        used.add((*key, r["boards"], r["policy"]))
        assert inputs.setdefault(key, r["trace"]) == r["trace"]
        assert r["proof10"] <= r["proof"] <= r["delivered"] <= r["far"] <= r["remote"]
        assert r["sample_got"] == r["got2"] + r["got3"] <= r["sample_n"] == r["from2"] + r["from3"]
        assert r["dm_proof"] <= r["dm_got"] <= r["dm_n"]
        assert r["alert_got"] <= r["alert_n"]
        assert r["peak_tx"] <= 1800 * S and r["seen_peak"] <= 192


def rollup(rows):
    group = defaultdict(list)
    controls = {}
    for r in rows:
        key = tuple(r[k] for k in ("boards", "protocol", "load", "copies"))
        group[key, r["policy"]].append(r)
        if r["policy"] == "control":
            controls[key, r["seed"]] = r
    out = []
    for (key, policy), rs in group.items():

        def total(k, rs=rs):
            return sum(r[k] for r in rs)

        def pct(k, n, total=total):
            return round(100 * total(k) / total(n), 4) if total(n) else ""

        diffs = [
            100 * (r["proof"] - controls[key, r["seed"]]["proof"]) / r["remote"]
            for r in rs
            if (key, r["seed"]) in controls
        ]
        bands = [100 * r["got" + i] / r["from" + i] for i in ("2", "3") for r in rs if r["from" + i]]
        out.append(
            dict(
                boards=key[0],
                protocol=key[1],
                load=key[2],
                copies=key[3],
                policy=policy,
                runs=len(rs),
                remote=total("remote"),
                proof=total("proof"),
                receipts=pct("proof", "remote"),
                proof10=pct("proof10", "remote"),
                groups=pct("heard", "listeners"),
                local=pct("local_proof", "local"),
                dm_n=total("dm_n"),
                dm_proof=total("dm_proof"),
                confirmations=pct("dm_proof", "dm_n"),
                dm10=pct("dm_ten", "dm_n"),
                alerts=pct("alert_got", "alert_n"),
                samples=total("sample_n"),
                arrived=total("sample_got"),
                delivery=pct("sample_got", "sample_n"),
                from2=pct("got2", "from2"),
                from3=pct("got3", "from3"),
                worst_direction=round(min(bands), 4) if bands else "",
                above99=sum(p > 99 for p in bands),
                directions=len(bands),
                legacy_blocked=total("legacy_blocked"),
                lc_blocked=total("native_blocked"),
                gateway_tx_s_h=round(total("gateway_tx_us") * 1800 / total("account_s") / S, 2),
                native_s_h=round(total("native_us") * 3600 / total("account_s") / S, 2),
                avoided=total("avoided"),
                queue_overflow=total("overflow"),
                native_drop=total("native_drop"),
                evict=total("evict"),
                feedback_drop=total("feedback_drop"),
                seen=max(r["seen_peak"] for r in rs),
                paired=len(diffs),
                wins=sum(d >= 0 for d in diffs),
                mean_delta_pp=round(sum(diffs) / len(diffs), 4) if diffs else "",
                worst_delta_pp=round(min(diffs), 4) if diffs else "",
            )
        )
    return out


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--summary", type=Path)
    cli.add_argument(
        "--policies",
        choices=POLICIES,
        nargs="+",
        default=[ADOPTED_POLICY],
        help="Default: coordinated calendar with one-beat gateway feedback (link3)",
    )
    cli.add_argument("--load", choices=primary.PROFILES, nargs="+", default=["event"])
    cli.add_argument("--boards", type=int, nargs="+", choices=primary.BOARDS, default=[3])
    cli.add_argument("--copies", type=int, nargs="+", choices=[1, 6], default=[1, 6])
    cli.add_argument("--seeds", type=int, nargs="+", default=primary.SEEDS)
    cli.add_argument("--workers", type=int, default=4)
    a = cli.parse_args(argv)
    jobs = list(product(primary.PRESETS, a.boards, a.load, a.seeds, a.copies, a.policies))
    if (
        not __debug__
        or a.workers < 1
        or len(jobs) != len(set(jobs))
        or a.output.exists()
        or (a.summary and (a.summary.exists() or a.output == a.summary))
    ):
        cli.error("Use assertions, distinct cases, a fresh output path and positive worker count")
    with Pool(a.workers) as pool:
        rows = list(pool.imap(trial, jobs))
    validate(rows)
    expansion.write(a.output, rows)
    if a.summary:
        expansion.write(a.summary, rollup(rows))
    print(len(rows), "trials")


if __name__ == "__main__":
    main()
