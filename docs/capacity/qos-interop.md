# MeshCore and Meshtastic under feeder pressure

**Both gateways use regional best effort by default in this replay.**
At surge load they filled all 6,720 spare positions across eight busy
runs. With no spare capacity they forwarded zero records. The replay
measures placement on one feeder. It stops before reception.

[QoS design](qos.md) · [96 runs](qos-interop.csv) · [Gateway scheduler](../../tools/loracell_gateway_qos.py) · [Tests](../../tools/test_loracell_gateway_qos.py)

## What fit

Each row pools eight seeds and 16 scored hours. The two legacy radios
share one scheduled SF7 uplink. The managed example gives MeshCore twice
the weight of Meshtastic. Both may use the other's idle share.

| Traffic | Policy | MeshCore placed / offered | Meshtastic placed / offered | Extra TX s/h |
|---|---|---:|---:|---:|
| Busy | Equal | 2,190 / 2,400 | 2,162 / 2,400 | 5.85 |
| Busy | Managed | 2,276 / 2,400 | 2,061 / 2,400 | 5.83 |
| Surge | Equal | 3,362 / 24,000 | 3,357 / 24,000 | 9.03 |
| Surge | Managed | 4,474 / 24,000 | 2,248 / 24,000 | 9.03 |
| Surge, full feeder | Equal | 0 / 24,000 | 0 / 24,000 | 0 |
| Surge, full feeder | Managed | 0 / 24,000 | 0 / 24,000 | 0 |

At surge, equal weights left 41,281 offers unserved. Of these, 563
failed to reach the gateway scheduler, 2,961 hit the adapter history
limit, 30,470 found their queue full and 7,287 expired after admission.
The 2:1 map redistributed scarce capacity. It created no new airtime.

Counts by protocol follow events **offered** in the middle two hours,
including losses and placements during drain. The CSV's unprefixed
`packed` and `extra_us` count **transmissions** in that window, including
work from warm-up. This explains 6,719 surge offers placed under equal
weights versus 6,720 occupied positions. Each busy surge seed filled
840/840 positions with either policy.

## Default policy and optional maps

`GatewayLink` runs after the native packer. The caller supplies occupied
bytes, remaining TX microseconds after reservations, and a required lock
flag. Lock all protected, retry and control parcels. Charge actual modeled
incremental airtime, including the 24-byte header on an empty turn.
No gateway record enters the native queue or earns custody. A crowded
gateway can lose its entire share. This intentionally protects the
native regional allocation and authorized alerts.

The [gateway adapter](../../tools/loracell_gateway.py) checks pinned
contacts, enrollment generation, direction, group permissions and
duplicates before mapping. Reject relayed input and ignore legacy
priority claims. The stress driver marks every import as an alert to
exercise that boundary. A legacy modem ACK never confirms native delivery.

The default divides 16 waiting records equally across the configured
protocol and direction rows. Four rows here allow four records each.
Discard work after 30 s or when its map expires. A managed map may
narrow permissions and weight competing records from 1 to 8. It cannot
grant a route. Overlapping or unknown bindings are rejected. Unmatched
traffic is refused when a map is supplied.

~~~python
# mc and mt are already provisioned Gateway instances.
from loracell_gateway_qos import GatewayLink, Rule

link = GatewayLink([mc, mt])  # equal best effort
managed = GatewayLink([mc, mt], [
    Rule(g.service, side, weight=weight, refill_us=16000, burst_us=64000)
    for g, weight in ((mc, 2), (mt, 1))
    for side in ("lc", "legacy")
])
~~~

The service binds identity, protocol, channel mapping and epoch.
`side` names the destination. Use `kind="dm", contact=17` to narrow a row
to one pinned contact or `kind="group"` for its configured group. Credits
refill once per existing 5 s opportunity, including locked turns.
Replace a changed binding with a new epoch and retire its old queue.
This is an offline Python API. It adds no radio field or router CLI.

## Reproduce and interpret

~~~sh
python3.11 -B tools/test_loracell_gateway_qos.py
mkdir -p artifacts/local
run=$(mktemp -d artifacts/local/interop.XXXXXXXX)
python3.11 -B tools/loracell_gateway_qos.py --output "$run/runs.csv"
cmp "$run/runs.csv" docs/capacity/qos-interop.csv
~~~

The [legacy edge simulator](../../tools/loracell_gateway_sim.py) runs
24 clients per radio with retries, background traffic, RF contention
and local Wi-Fi losses. Each four-hour trace uses the listed seed for
MeshCore US and seed + 1 for Meshtastic MediumFast. Per protocol per
hour, the two loads offer 120 or 1,200 DMs and 30 or 300 group imports.
Surge moves about half the imports into ten minutes. Each policy reuses
the same adapter events. The off control disables gateway forwarding.

Every scored two hours has 1,440 turns under one QK authorization per
10 s. The fixture locks 144 alert turns and 144 retries. The remaining
1,152 native turns have 168 or 216 bytes occupied, leaving 840 single
48-byte positions on the busy feeder and none on the full feeder.
Every turn retains the 30 ms guard. The test checks equal native
occupancy and locked turns across policies by construction.

Native arrivals, alert eligibility and reservations are scripted.
Gateway payloads use a fixed 48-byte allowance. The test omits wire
encoding, native loss changes from longer frames, endpoint delivery,
receipts, outbound radio contention and live interoperability.
The historical gateway and tunnel studies retain their original policies.

© 2026 Jonathan Yantis. Documentation and code MIT. Original simulation data CC BY 4.0.
