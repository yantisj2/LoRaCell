#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""One R2 outbound queue after reconnect. No simulated user messages."""
import argparse
from collections import Counter
from pathlib import Path
import random
from tempfile import TemporaryDirectory

import loracell_r2 as r2
from loracell_interregion import parcel
from loracell_region_scale import save

SIZE = 511
PLANS = ("flood", "paced", "durable", "paced-mask", "durable-mask")


def masks(indices):
    """Two scoped 256-bit withdrawal maps. No positive grants in these objects."""
    bits = [0, 0]
    for idx in indices:
        if not 0 <= idx < SIZE:
            raise ValueError("Foreign prefix outside table")
        block, offset = divmod(idx, 256)
        bits[block] |= 1 << offset
    for block, v in enumerate(bits):
        if v:
            yield block, v.to_bytes(32, "big")


def unpack(block, bits):
    if block not in (0, 1) or len(bits) != 32:
        raise ValueError("Malformed withdrawal")
    mask = int.from_bytes(bits, "big")
    if block == 1 and mask >> 255:
        raise ValueError("Unassigned prefix")
    return tuple(block*256+i for i in range(256) if (mask >> i) & 1)


def run(lib, plan, every, burst, seed):
    """Probe the same turnover and link outcomes. Never enable a stale table."""
    assert plan in PLANS and 0 < burst <= 120 and every in (1, 2, 4)
    mode = plan.split("-")[0]
    q = r2.Queue()
    lib.lc_init(q)
    b = r2.Batch()
    trace = random.Random(seed)
    c = Counter()
    tokens = []
    retry = []
    # A generation stays present after withdrawal. Missing and withdrawn differ.
    installed = [0 if mode == "durable" else -1]*SIZE
    expected = [0]*SIZE
    restored = None
    pending = 0
    # Fixed dispersed IDs, covering both halves while avoiding the live edit range.
    withdrawn = tuple((i//2)*4+(i%2)*256 for i in range(burst))
    pending_withdrawals = set(withdrawn)

    def add(kind, idx, version):
        c[kind] += 1
        token = len(tokens)
        tokens.append((kind, idx, version, tick))
        row = r2.Record(ready=tick, expires=tick+12, token=token, kind=r2.tr.DATA)
        if lib.lc_put(q, row, int(kind == "probe" and plan != "flood")) < 0:
            c[kind+"_miss"] += 1

    for tick in range(384):
        good = trace.random() >= .03
        if tick == 0:
            if plan == "flood":
                for i in range(SIZE):
                    add("snapshot", i, 0)
            for i in withdrawn:
                expected[i] = 1
            changes = masks(withdrawn) if plan.endswith("-mask") else withdrawn
            for idx in changes:
                add("withdraw", idx, 1)
        if tick < 360:
            if tick % 6 == 0:
                add("probe", None, None)
            if tick % 30 == 15:
                i = SIZE-1-tick//30
                expected[i] += 1
                add("edit", i, expected[i])
        if tick % every:
            continue
        if mode == "paced" and tick < 360 and not pending_withdrawals:
            # The durable source enumerates an immutable snapshot by cursor.
            # Do not enqueue a table of records ahead of live work.
            for _ in range(min(3, SIZE-pending, max(0, 8-q.used))):
                add("snapshot", pending, 0)
                pending += 1
        fresh = []
        for token in retry:
            kind, _, _, ready = tokens[token]
            if tick-ready < 12:
                fresh.append(token)
            else:
                c[kind+"_miss"] += 1
        retry = fresh
        if not retry:
            lib.lc_pack(q, tick, tick, False, b)
            for i in b.expired[:b.discarded]:
                c[tokens[q.records[i].token][0]+"_miss"] += 1
            retry = [q.records[i].token for i in b.taken[:b.n]]
        if not retry:
            continue
        c["air_us"] += parcel(*([48]*len(retry)))[1]
        if not good:
            continue
        for token in retry:
            kind, idx, version, ready = tokens[token]
            assert tick-ready < 12
            c[kind+"_ok"] += 1
            if kind == "probe":
                c["probe30"] += tick-ready < 3
                continue
            indices = unpack(*idx) if isinstance(idx, tuple) else (idx,)
            for i in indices:
                if kind == "withdraw":
                    pending_withdrawals.remove(i)
                    c["last_withdraw_s"] = 10*(tick+1)
                if version < installed[i]:
                    c["older_filtered"] += 1
                installed[i] = max(version, installed[i])
        retry = []
        if restored is None and installed == expected:
            restored = 10*(tick+1)
    assert not retry and not q.used
    for k in ("probe", "withdraw", "snapshot", "edit"):
        assert c[k] == c[k+"_ok"]+c[k+"_miss"]
    assert all(installed[i] == 1 for i in withdrawn if i not in pending_withdrawals)
    return dict(plan=plan, every=every, burst=burst, seed=seed, peak=q.peak,
                withdrawn=burst-len(pending_withdrawals), first_current_s=restored if restored is not None else "",
                stale_end=sum(a != b for a, b in zip(expected, installed)),
                pending_source=SIZE-pending if mode == "paced" else 0,
                **{k: c[k] for k in ("probe", "probe_ok", "probe30", "withdraw_ok",
                                     "last_withdraw_s", "edit_ok", "snapshot", "snapshot_ok",
                                     "older_filtered", "air_us")})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    if not __debug__:
        p.error("Enable assertions")
    with TemporaryDirectory() as tmp:
        lib = r2.library(r2.build(tmp))
        save(args.output, (run(lib, plan, every, burst, seed)
             for seed in range(74000, 74064) for every in (1, 2, 4) for burst in (4, 24)
             for plan in PLANS))


if __name__ == "__main__":
    main()
