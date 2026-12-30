# LoRaCell 1G · migrating a legacy backbone

This first experiment isolates a single gateway attempt. The [operator migration study](loracell-migration.md) adds protocol-specific client attempts, receipt deadlines, partial cutovers and shared-controller load. Use that study for planning.

Start with **one selected group on one legacy channel**. Keep legacy DMs on
their current path while testing actual client timeouts. In the mixed
MeshCore case, the group pilot increased out-of-area listener reach from
57.2% to 78.9% at an extra 15.9 radio-seconds/h across the LoRaCell backbone.
It used existing scheduled backhaul radios. Each participating site still
needs a separate radio for its legacy channel.

[Scenario results](loracell-compat.csv) · [Individual trials](loracell-compat-seeds.csv)
· [Simulation](../tools/loracell_compat.py) · [Tests](../tools/test_loracell_compat.py)
· [Native outage study](loracell-outage.md)

## One carrier and two to four gateways

At each participating hub a fixed-channel legacy radio connects to the
LoRaCell router over local Wi-Fi. The operator selects either MeshCore or
Meshtastic for that service. Use the same protocol, preset and channel
at the other end. The gateway passes the original protocol's traffic
between segments. It provides no translation between protocols, client
enrollment or Internet service. Local legacy DMs stay local.

Use a small table at the edge to bind each allowed destination or group
to a path. The core looks up the incoming link and a short label,
swaps labels at each hop and replicates a group only where paths split.
This borrows [label switching from MPLS](https://www.rfc-editor.org/rfc/rfc3031.html#section-3.13).
The experiment uses static bindings on a four-hub ring. Establish primary
and approved detour paths in advance. Drop unknown bindings and expired
traffic. Keep routing announcements local and disable return export of
a packet received from a tunnel. For each traffic class, choose either
the old trunk or the tunnel to avoid parallel floods.

* Use six bytes per record. The label and ingress sequence each take two
  bytes. Remaining hops and length each take one. A 216-byte LoRaCell
  parcel with 24 bytes of assumed authenticated framing leaves at most
  186 bytes for one original frame. Drop oversized frames. A fresh session
  is needed before sequence reuse. The study accounts for opaque packet
  lengths and metadata, without serializing live packets or processing keys.
* Carry a DM once per directed edge. Carry its real recipient receipt
  separately, also once. A gateway never acknowledges delivery on behalf
  of a user. No tunnel retries, custody or group receipts. Limit transit
  to three hops and 30 seconds. Queue up to 16 records per next hop. The
  model tracks 256 identities over 60 seconds with simulator-wide visibility.
  Distributed identification and loop suppression remain to be verified.
* At the edge, verify both directions of direct paths, hop limits, packet
  identity, duplicate handling and forwarding permissions before enabling
  DMs. MeshCore exposes [bridge handling](https://github.com/meshcore-dev/MeshCore/blob/main/src/helpers/bridges/BridgeBase.cpp#L30-L45)
  and [repeater hooks](https://github.com/meshcore-dev/MeshCore/blob/main/examples/simple_repeater/MyMesh.cpp#L559-L585).
  For Meshtastic, check [next-hop routing](https://github.com/meshtastic/firmware/blob/develop/src/mesh/NextHopRouter.cpp),
  [reliable routing](https://github.com/meshtastic/firmware/blob/develop/src/mesh/ReliableRouter.cpp#L60-L90)
  and [channel forwarding settings](https://meshtastic.org/docs/configuration/module/mqtt/).
  No broker participates in this experiment. These sources identify checks
  for an implementation. Compatibility with unmodified firmware is unproven.

## Estimated migration cost

Each row pools eight seeds. DM percentages count all DMs offered between
legacy segments, including losses on either access hop. A confirmation
requires a receipt at the sender within the given time. Group reach counts
individual intended remote listeners within 60 seconds. Extra TX is the
increase in aggregate LoRaCell backhaul transmission seconds per hour.
Total TX adds all legacy transmitters to that increase and excludes the
unchanged native network. Concurrent radios count separately.

| Mixed MeshCore, 64 users, 384 DMs/h | Confirmed 10 s | Confirmed 60 s | Inside timer estimate | Group reach | Extra TX s/h | Total TX s/h |
|---|---:|---:|---:|---:|---:|---:|
| Parallel legacy trunk | 54.2% | 54.2% | 54.2% | 57.2% | 0 | 605.5 |
| Selected groups only | 55.1% | 55.1% | 55.1% | 78.9% | 15.9 | 590.3 |
| DMs and groups in silent turns only | 14.3% | 41.1% | 6.4% | 53.8% | 41.5 | 293.4 |
| Also use free space in status frames | 62.7% | 73.6% | 29.1% | 83.5% | 48.4 | 335.7 |
| Also share fresh native data frames | 69.8% | 72.7% | 40.3% | 82.4% | 46.5 | 333.6 |
| Shared plus a dedicated pair at 0–3 | 70.1% | 72.8% | 51.2% | 83.7% | 52.1 | 338.6 |
| Shared plus one radio at each of four hubs | 74.6% | 74.6% | 55.4% | 82.7% | 58.7 | 345.9 |
| Shared including background traffic | 69.6% | 72.4% | 39.4% | 83.2% | 92.6 | 480.7 |

**The limiting factor was often time to the next turn.** With sharing,
2,593 of 3,046 remote DMs arrived, 2,214 returned receipts within 60 s
and 1,227 returned them inside the estimated client timer. During the
15-minute cut, 234 of 354 remote DMs generated across the region returned
receipts within 60 s. Across seeds, the overall 60 s rate ranged from
67.1% to 74.7%. Two extra radios improved early receipts more than
eventual confirmations. Four barely exceeded the old path on the timer
measure. Small differences between plans are uncertain.

The timer proxy uses [MeshCore's companion direct timeout](https://github.com/meshcore-dev/MeshCore/blob/main/examples/companion_radio/MyMesh.cpp#L809-L817)
and [coefficients](https://github.com/meshcore-dev/MeshCore/blob/main/examples/companion_radio/MyMesh.cpp#L103-L106).
We count from creation using `500 + (6 × floor(airtime_ms) + 250) × (path_hashes + 1)` ms.
A 42-byte example with two hashes gives 4.382 s. The shorter advertised
gateway path can also shorten the wait the client allows. Verify timer
start, path representation and app behavior on devices. Meshtastic rows
use fixed comparison deadlines only.

| One attempt per DM | Legacy users | DMs/h | Old path confirmed 60 s | Shared confirmed 60 s | Shared group reach | Extra TX s/h | Increase over native backhaul TX |
|---|---:|---:|---:|---:|---:|---:|---:|
| MeshCore sparse | 16 | 96 | 67.2% | 75.9% | 88.9% | 8.4 | 0.48% |
| MeshCore mixed | 64 | 384 | 54.2% | 72.7% | 82.4% | 46.5 | 2.63% |
| MeshCore moderate | 96 | 576 | 48.5% | 74.9% | 85.1% | 69.6 | 3.93% |
| Meshtastic sparse | 16 | 96 | 63.5% | 73.9% | 86.7% | 10.3 | 0.59% |
| Meshtastic mixed | 64 | 384 | 54.4% | 72.9% | 84.0% | 55.9 | 3.16% |
| Meshtastic moderate | 96 | 576 | 48.4% | 75.4% | 85.3% | 84.0 | 4.75% |

The mixed MeshCore shared trial saved about 45% of aggregate legacy plus
incremental TX. Of 19,002 parcels carrying tunneled data, 14,513 shared
an existing native frame. The 19,589 forwarded records used 761,253 bytes
of modeled legacy data, 117,534 label bytes and 107,736 standalone header
bytes. There were 595 link erasures, 25 expirations and 39 local Wi-Fi
losses. Peak queue depth was four and peak history was 24. No queue
overflow occurred. Forwarding background frames nearly doubled extra TX.

## Where the result changes

* **Client attempts matter.** Allowing up to three legacy sends five
  seconds apart raised mixed MeshCore confirmation to 84.7% on the old path
  versus 76.1% with sharing. The tunnel filters same-ID repeats. A client
  that assigns new IDs would change this result. Test this first.
* **Receiver isolation matters.** Losing gateway reception during overlapping
  eligible co-located backhaul TX reduced shared confirmation to 50.5%.
  This sensitivity covers only observed eligible turns and one direction
  of interference. Measure blocking and antenna isolation at each site.
* **Traffic and geography matter.** Removing the old ridge relays raised
  the parallel control to 61.8%. Quadrupling chat and groups in the
  original mixed layout gave 37.1% parallel and 74.2% shared, with an
  extra 181.9 TX s/h or 10.3% of native backhaul TX. These variants change
  one condition at a time. No legacy configuration here establishes 99%.

## Method and scope

The [compiled controller](loracell-r2.md) uses 192 queue entries and
the 6/5 Wi-Fi profile. The 24-site, 28-radio native simulation includes
DMs, multicast and sensors. Four hubs use a LoRa ring. Link 0–3 is down
for 15 minutes. New traffic can detour after 60 s and returns to the
normal path 120 s after repair. The old ridge path stays up. Each
four-hour native run contributes two middle hours for message scoring
and four hours for TX accounting. Eight native runs yielded 134,454
native confirmations from 135,054 planned DMs by conversation close.

Each of 72 scenarios replays the same eight native traces, for 576
overlay trials. Matching the recorded native outcome digest and
transmit time is a control. The overlay cannot change native performance
in this replay. It excludes occupied retries, failed handoffs and broken
links. It uses actual losses for shared parcels, 3% random loss on new
turns, 3 ms per local Wi-Fi handoff and 0.1% Wi-Fi loss. A radio pair
adds eight two-way exchanges per 10 s at 0–3. Four added radios provide
four exchanges per adjacent link per 10 s. The model checks the chosen
50% TX planning budget. It does not test longer frames changing native
losses, joint scheduling on the controller, extra memory or hardware.

The sparse case places eight users at hubs 0 and 3. The mixed case uses
24, 8, 8 and 24. Moderate uses 24 at each. Each area offers six independent
DMs, one group post and three background packets per user-hour with
staggered five-minute peaks. Half the DMs on average leave the area.
One quarter of users subscribe. Text sizes are 16, 32 and 64 bytes.
The old trunk uses one intermediate repeater per adjacent pair of served
areas. The group pilot keeps those paths for DMs and background. Full
migration retires those repeaters and keeps background local.

Legacy delivery uses known routes, randomized carrier checks, half-duplex
contention, hidden collisions and simplified broadcast suppression with
a five-relay limit. Client loss is 4%, or 12% for one in six IDs. Relay
loss is 3%. This is a common workload with approximate protocol airtime,
without firmware-specific route discovery, default retry behavior or a
full managed flooding model. The results compare migration choices
under these assumptions. They are unsuitable for ranking real networks.

The MeshCore fixture uses SF7 at 62.5 kHz and the Meshtastic fixture uses
[MediumFast](https://meshtastic.org/docs/overview/radio-settings/) at SF9
and 250 kHz. LongFast at this model's 48 and 37 bytes would take about
600 and 518 ms, above the selected 400 ms burst limit. The example
removes overlapping 500 kHz centers plus a nominal 100 kHz guard before
the keyed permutation. One aligned legacy carrier leaves 31 of 32
centers, or 30 for a straddling MediumFast carrier. Synthetic keys
exercise the model. Channel checks cover overlay-bearing core frames,
with 30 ms turn guards and up to 325.888 ms RF per scheduled SF9 parcel.
This is neither a full coexistence test nor a regional compliance finding.

## Reproduce

Run from the LoRaCell repository with Python 3.11 and a host C compiler.

```sh
python3.11 -B -m unittest discover -s tools -p 'test_loracell_compat.py'
python3.11 -B tools/loracell_compat.py --seeds 61305 --modes us --segments mixed --cases normal --plans parallel groups shared
python3.11 -B tools/loracell_compat.py --workers 5 --per-seed docs/loracell-compat-seeds.csv > docs/loracell-compat.csv
```

Jonathan Yantis. Code and text under [MIT](../LICENSE). Original simulation
datasets under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
