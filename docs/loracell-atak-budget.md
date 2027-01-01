# LoRaCell 2G (TDMA) · Airtime for ATAK position reports

[Service proposal](loracell-atak.md) · [Shared calendar](../tools/loracell_shared.py) · [Parcel packing](../tools/loracell_recovery.py)

**Reserve capacity for each crew leader first.** Both simulated field sites
had space for two additional 48-byte records toward dispatch in every
minute checked. Raising that requirement to ten records left 69 of 960
busy site-minutes short. In the worst minute only two records fit.

This is a count of unused space in a Python simulation of **ordinary LC
traffic**. No ATAK packets were sent. Each shortfall counts one site and
one minute where the proposed load exceeded the available space. Records
could wait for a later minute. Even when the bytes fit, arrival order,
losses, freshness and receipt timing remain open.

## One six-person crew per field site

Assume a fresh position every 30 seconds while moving and every 60 seconds
while stopped. Each update costs one [compact record](loracell-recovery.md).
The same minutes are tested against each column. Up goes to dispatch.
Down carries the other crew leader's updates. Each cell also needs separate
client airtime.

| Background | Site-minutes | Fewer than 2 up, leader only | Fewer than 10 up, four moving and two stopped | Fewer than 12 up, all moving | Fewer than 2 down |
|---|---:|---:|---:|---:|---:|
| Light (`eighth`) | 960 | 0 | 13 | 24 | 0 |
| Busy (`plus`) | 960 | 0 | 69 | 131 | 1 |

With all six moving, forwarding five-second fixes would require 72
records/minute per site. The feeder has at most **24** even if empty.
At the proposed rates the cell would broadcast 12 local fixes and two
visiting leader fixes per minute. At [SF8, 500 kHz, 4/6](../tools/qk_cell.py),
one 64-byte frame takes 64.64 ms. Fourteen separate frames per minute
cost 54.3 transmit seconds/hour at that tower. Add uplinks, scheduling
guards, control, chat, retries and relay traffic separately. Both frame
sizes are design budgets pending a complete protected encoding.

## What was counted

- The [ordered replay](../tools/loracell_repair_order.py) used 416 stationary
  clients, shifting demand, four hubs in a ring and 20 extensions. Each
  site had one radio and each hub a second radio (`range4`).
  Sites 8 and 12 each have an SF7 link to hub 0. Dispatch would connect
  there over the site LAN. These paths never test a second district.
- Each load used seeds 61305, 61319, 61330 and 61342. Two sites × four
  seeds × 120 non-overlapping minutes from the middle two hours gives 960
  site-minutes per load. The sites share a hub and the windows are correlated.
  The two loads have different background workloads.
- Each ten-second beat has one turn each way on each selected feeder.
  A 216-byte parcel has a 24-byte envelope and room for up to four
  48-byte objects. Count only complete spaces after packing. A retry or
  full custody window gives zero. Credit idle or status-only turns with
  four spaces assuming a fresh parcel can carry the status. That is
  optimistic. Extra traffic would change custody, retries and airtime.
  No capacity has been booked or tested on a radio.

<details>
<summary>Reproduce the four shortfall counts per seed from the repository root</summary>

The observer reads the queue before and after each scheduled turn.
It checks each workload against the [saved ledger](loracell-refresh/loracell-service-seeds.csv)
and uses a fresh local cache. Sum the four output rows for each load.

~~~sh
mkdir -p artifacts/local
python3.11 -B - <<'PY'
from collections import Counter
from pathlib import Path
from tempfile import mkdtemp
from unittest.mock import patch
import sys
sys.path.insert(0, "tools")
import loracell_repair_order as order
from loracell_service import rec, trial
from simulate import saved_rows

cache = Path(mkdtemp(dir="artifacts/local", prefix="tak-budget."))
print(cache, flush=True)
send = rec.shared.Ledger.send

def observe(self, i, radio, up, now, width, sf, ends=None):
    site, hub = self.edges[i]
    args = self, i, radio, up, now, width, sf, ends
    if site not in (8, 12) or not rec.START <= now < rec.END:
        return send(*args)
    assert sf == 7 and hub == 0 and ends[0][1] == 0
    c = (self.up if up else self.down)[i].custody
    seq = c.seq
    blocked = c.due(now) is not None or (bool(c.pending) and seq - min(c.pending) >= 8)
    send(*args)
    if c.seq != seq:
        assert not blocked and c.seq == seq + 1
        free = (216 - c.pending[seq].size) // 48
    else:
        free = 0 if blocked else 4
    key = (site, up, (now - rec.START) // (60 * rec.S))
    turns[key] += 1
    room[key] += free

for load in ("eighth", "plus"):
    for seed in (61305, 61319, 61330, 61342):
        turns, room = Counter(), Counter()
        with patch.object(rec, "Recovery", order.Small), patch.object(rec.shared.Ledger, "send", observe):
            row = trial(("range4", "ring", load, seed, cache))
        ref, = saved_rows("dynamic", load, ["ring"], [seed], ["range4"])
        assert row["trace"] == ref["trace"] and row["counts"]["all_planned"] == int(ref["all_planned"])
        assert len(turns) == 480 and set(turns.values()) == {6}
        print(load, seed, [sum(v < n for (_, up, _), v in room.items() if up == direction)
                           for direction, n in [(True, 2), (True, 10), (True, 12), (False, 2)]], flush=True)
PY
~~~

</details>

Text and code MIT. Original simulation data CC BY 4.0. See [provenance](../PROVENANCE.md).
