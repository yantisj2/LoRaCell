# Experimental fast roaming for vehicle trackers

Keep this out of the standard service profile. Even with fast local admission,
at 130 km/h most vehicles lost the old cell before completing the move in
100 m of overlap. For ordinary service use the [corridor study](highway.md).

[Simulator](../../tools/loracell_vehicle.py) · [312 trials](vehicles.csv) ·
[Public discovery](vehicle-discovery.csv) · [Report forwarding](vehicle-forward.csv)

## Move authorization off the critical path

The proposed service bit makes a client **eligible**. The home network
authorizes a corridor and the visited operator limits seats. A vehicle
cannot select its own priority. In the experiment each corridor consists
of three short-range sites with one collector hub. Reserve one unique slot
per admitted vehicle at each of those sites. Release unused capacity at
a planned schedule change. Refuse new requests first under pressure.
The simulation enforces a fixed quota. Admission based on live service
quality remains a proposal.

1. At registration, keep the long-lived credential at home. Preposition
   short-lived, target-specific verification context and a slot at each
   permitted site. A public ID is only a discovery hint. Refresh each
   authorization every 15 minutes with two minutes of overlap. Lost
   refreshes can interrupt service. Revocation or lost context closes
   the slot until authorization is restored.
2. A vehicle reads authenticated control, then sends a fresh proof for
   the target, slot and current opportunity. A prepared vehicle can use
   the previous site's current grant to book that proof within the same
   frame. An incorrect prediction waits for target control. The target
   must validate each proof locally before using the reading. A returned
   authenticated bitmap confirms attachment. No bitmap proves receipt
   by a message recipient.
3. Send a verified position on the existing path to the parent collector.
   In MPLS terms, one forwarding class can cover many sources. Resolve
   the local slot in the context of the ingress, lease and generation.
   Keep a shared next hop, with no per-vehicle label distribution or
   core path setup on each move. A shared alternate next hop is a future
   option. These healthy-ring runs measure no bypass gain.
4. Maintain the authoritative downstream locator separately. For DMs
   keep [home commitment and the receipt journal](../loracell-roam-proof/findings.md).
   A new proof by itself cannot move a return address. The simulation
   tests vehicle positions and local attachment, not a migrating DM session.

These choices adapt the scope of [Wi-Fi fast transition](https://www.cisco.com/c/en/us/td/docs/wireless/controller/9800/17-18/config-guide/b_wl_17_18_cg/m_fast_transition_ewlc.html),
[one-round-trip ERP](https://www.rfc-editor.org/rfc/rfc6696.html#section-3),
[5G conditional handover](https://www.etsi.org/deliver/etsi_ts/138300_138399/138300/18.09.00_60/ts_138300v180900p.pdf#page=99)
and [target-specific security contexts](https://www.etsi.org/deliver/etsi_ts/133500_133599/133501/18.05.00_60/ts_133501v180500p.pdf#page=91).
[MPLS forwarding classes](https://www.rfc-editor.org/rfc/rfc3031.html#section-2.1)
and [shared bypasses](https://www.rfc-editor.org/rfc/rfc4090.html#section-3.2)
inform the routing design. LoRaCell does not carry those protocols on air.

## How much does local authorization buy?

At 130 km/h, a 1 km visit lasts 27.69 s and 100 m lasts 2.77 s.
There were 6,240 mandatory visits and 5,760 planned positions per row
across four half-hour drives. Each drive started with 24 attached vehicles.
A switch counts only after decoding the response before departure.
A fresh position reaches the parent within 60 s of sampling. The tower can
forward an approved reading even if its activation reply was missed.

| Authority and control | Switched | Within 10 s | Within overlap | Fresh fixes |
|---|---:|---:|---:|---:|
| Home, 5 s, push approval | 54.42% | 0% | 0% | 86.34% |
| Nearby hub, 5 s, push approval | 73.14% | 28.14% | 0% | 89.50% |
| Target, 10 s | 95.98% | 62.60% | 5.35% | 93.32% |
| Target, extra 5 s hint | 96.43% | 87.52% | 21.94% | 93.56% |
| Prepared, 50% correct | 96.75% | 75.72% | 21.31% | 93.51% |
| Prepared, 90% correct | 96.65% | 85.99% | 33.93% | 93.39% |

The two remote approaches retain one unapproved reading per slot until
the server responds. Push uses the first available bitmap after approval.
Without push, a further successful contact is required. The home and
nearby results then fall to 51.25% and 70.99%. These controls share the
experimental vehicle slots. They differ from ordinary roaming.

With 90% correct predictions, the 24 vehicles generated **576** lease
refresh records versus **15,163** check and return records for home approval.
That saves 96.2% of those logical records. All simulated inter-site radio
time, including forwarding and retries, fell from 4,271 to 1,016 seconds
summed across links and runs. The cost of initial provisioning is excluded.
The estimate assumes one 48-byte refresh per vehicle per target and no
extra air bytes for a stable corridor schedule in existing grants. Revisit
this assumption at wire design. At 60 km/h the prepared case completed
2,040/2,880 visits in 100 m. At 130 km/h the counts were 2,117, 5,004
and 5,759 of 6,240 for 100, 300 and 500 m. Changing overlap only changes
the deadline. It adds no RF margin or extra reception.

**Weak links still fail.** At 130 km/h the prepared case delivered
1,121/1,320 weak-client readings in a minute. One track went over
20 minutes without a newer position. The second seed set reached
6,093/6,240 switches and 5,421/5,760 timely positions across all clients.
A high average can conceal an unusable track.

## ID broadcasts

Keep public discovery slow. In the separate cold scan, a four-site random
schedule with one transmit and one listen window per 200 s cost 0.10%
of each site's calendar. It found the correct target during 76/6,240
overlaps at 130 km/h. Even an exclusive target every 5 s found only
2,910/6,240, consuming 2% in 100 ms reservations per target. The private
extra hint costs 33.92 ms once per 10 s, or 0.339% TX, inside the proposed
vehicle allocation. Prebooking needs no extra ID transmission.

The cold scan reuses the [public packet](../loracell-site-beacons.md)
and 30 ms tuning delay. It models a shared 5% erasure and a 10% receiver
loss. Only the 200 s case models collisions. Faster schedules are optimistic
single-target comparisons, unintegrated with normal tower service.

## What does it cost residents?

Four runs per row at 130 km/h. Each scores two hours in a four-hour
mixed-load trial. The 54,906 planned resident turns include blocked replies,
about 6,863 DMs/h across the 24-site region. Confirmations require the
recipient's proof at the sender within an hour of the conversation opener.
Regional reach counts listener opportunities. There were 25,441 of them.

| Vehicles admitted | DM confirmed | DM delivered ≤10 s | Group ≤60 s | Group eventual | Routine collected | Fix ≤60 s |
|---|---:|---:|---:|---:|---:|---:|
| None | 99.756% | 52.28% | 91.53% | 99.87% | 98.40% | — |
| 8, SF8, two copies | 99.740% | 51.67% | 87.82% | 99.89% | 98.34% | 95.68% |
| 8, SF9, three copies | 99.729% | 51.79% | 91.80% | 99.91% | 98.42% | 96.78% |
| 24, SF8, two copies | 99.678% | 50.31% | 88.26% | 99.89% | 98.38% | 93.23% |

All four rows delivered 1,536/1,536 alarms within 180 s. The eight-vehicle
SF9 case used 35.9 s of uplink RF per vehicle-hour versus 15.1 s at SF8.
It lost 15 more resident confirmations than the control. The control itself
missed 99.9%. Small differences on four seeds cannot establish protection.
At lighter loads (`1,418 and `2,759 resident DMs/h), SF9 confirmations
were 99.780% and 99.882% versus 99.824% and 99.887% for residents alone.

In the excess-demand test 48 applicants competed for 8 or 24 positions.
Rejections consumed no vehicle airtime. Rejected applicants' ordinary
fallback traffic is outside the test. Smaller quotas also select different
clients, so compare link choices at equal quota. Treat the service as a
separate, capped experiment.

### Uplink-only option

[LoRaWAN passive roaming](https://lora-alliance.org/wp-content/uploads/2020/11/TS002-1.1.0_LoRaWAN_Backend_Interfaces.pdf#page=22)
separates forwarding from session ownership. A similar collector-only
experiment verifies reports under the current corridor schedule and never
transfers the downstream binding. With eight vehicles, SF9 and up to three
copies, 1,868/1,920 positions reached the collector within a minute at
130 km/h, up from 1,860 with activation. It removes activation TX, keeps
the same calendar reservation and cannot establish a two-way switch.
The switch fields in forward-only rows are zero by construction.

## Reproduction and limits

```sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/vehicle.XXXXXXXX)
python3.11 -B tools/loracell_vehicle.py --study --workers 4 --out "$out/vehicles.csv"
python3.11 -B tools/loracell_vehicle.py --public --out "$out/vehicle-discovery.csv"
python3.11 -B tools/loracell_vehicle.py --plans forward forward2 forward9 prepared prepared2 edge3x --out "$out/vehicle-forward.csv"
for f in vehicles vehicle-discovery vehicle-forward
do
  cmp "$out/$f.csv" "docs/capacity/$f.csv"
done
```

- The driver uses the five-second service calendar on the 28-radio ring.
  Two mobile windows displace 13.79% of each participating radio's
  calendar, or 6.83% with two positions. The short layout leaves open
  contention and the normal ACK map. It disables incompatible resident
  lease indices across the three waves. One 40-byte upload can carry a
  16-byte position plus control. Activation uses one 24-byte map for
  successful requests. Each RF turn includes a 30 ms guard.
- The prepared plans use existing ten-second control and slots approximately
  five seconds apart. Position copies are unconfirmed. At most two or
  three transmissions carry a given reading. A newer sample replaces the
  previous one every 30 s. The first report reaching a parent wins.
- Seeds 81500–81503 drive the main comparisons. Seeds 82600–82603
  repeat selected vehicle-only cases. Movement uses exact elapsed time.
  The mobile link retains each vehicle's margin, slow fading and a
  one-minute weak-client outage every 30 minutes. It does not model
  GPS errors, Doppler, actual road geometry, co-site isolation or clock
  qualification. Mixed trials match offers, without identical packet losses.
- Filter on `cohort=all` for network totals. Weak rows are subsets.
  `seconds` is the scored duration. `link_us` totals backhaul RF over
  the entire run. `reserved_us` sums held time across the 12 sites in
  the scoring window. `expired` counts missed appointments. Final partial
  visits and missing samples remain in the denominators.
- The credential checks use modeled verifier outcomes and a per-target
  freshness floor. No real key exchange, wire encoding, radio or firmware
  acceptance is demonstrated. The public hint never grants access.

Code and text © 2026 Jonathan Yantis, MIT. Simulated data © 2026
Jonathan Yantis, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
