# LoRaCell 2G (TDMA) · Recovery under uneven load

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

**One radio per site is a viable simulation candidate for a migration trial.**
At 8,443.5 planned DMs/h, the recovery schedule averaged 99.27% confirmation.
It passed 37 of 48 runs. Adding a feedback bitmap raised that to 40 of 48.
Four extra hub radios with the bitmap passed 41. None met 99% in every run.
The extra radios helped group latency more than confirmation reliability.

[Interactive comparison](../sites/loracell/public/compare.html#recovery) ·
[Earlier schedules and deadlines](loracell-delivery.md) ·
[Traffic assumptions](loracell-radio-comparison.md) ·
[Mesh model limitations](loracell-field-audit.md)

This is an offline QK-TDMA experiment. It leaves frozen v1 and all device
targets unchanged. No measured gateway compatibility, radio coexistence or
clock qualification is implied.

## What changed

1. The control uses the previous SF10 downlink layouts, `range` for 24
   single-radio sites and `range4` with a second radio at each of four hubs.
   The two layouts also differ in feeder and backbone turns. The hardware
   comparison includes that scheduling change.
2. Compact backhaul (`pack`) omits the fixed 20-byte IPv4 and 8-byte UDP
   headers on a known point-to-point LoRa peer link. The peers must
   reconstruct those fields from authenticated link context, with a
   negotiated format and a defined checksum procedure. This is a conditional
   byte budget. It preserves the 24-byte link envelope, sealed objects,
   selective custody, retry sizes and standalone status traffic. A 216-byte
   parcel can now hold four 48-byte objects instead of three. The packer adds
   at most one object. Local IP remains on site. No Internet links connect sites.
3. Recovery (`room`) adds a bounded second chance after the ordinary early
   repeats. The destination tower retains up to 192 pending DMs and schedules
   another downlink at 12, 36, 90 and 180 beats after the first attempt if
   it still lacks a return. The first of these is roughly two minutes later.
   Receiving the matching client receipt stops later timer events. Jobs already
   queued may still transmit. A sender tracks up to 32 outstanding messages
   and can ask its home tower at ages 18, 45 and 90 beats. A request consumes
   an ordinary full-size uplink. Only an existing, unexpired client receipt in
   the tower's 512-entry cache can be sent back. A tower acceptance gives
   zero endpoint confirmation credit. The scheduled offsets refer to beat
   boundaries. Queues, expiry and missed grants affect actual service.
4. Recovery also groups inbound star transfers ahead of outbound transfers,
   bases optional service on six hub and 26 busy-town positions, and advertises
   idle hub return positions in a spare grant byte where it fits. A rotating
   client may use such a position only when it is clear of possible receipts
   and priority service. Actual dispatch still requires a physical slot.
5. Extra feedback (`mask`) adds the existing eight-byte gap report on
   scheduled town uplinks when possible. It charges 72 bytes instead of 64
   when used. A client can report only gaps it learned about. The later
   `resend` sensitivity also puts the original sealed DM in the full-size
   receipt query. The home tower suppresses duplicates using a bounded window
   of 32 accepted IDs per sender, rejecting older IDs. This assumes ordered
   identifiers within one authenticated admission.

A beat lasts 10 seconds, a full control schedule recurs every 60 seconds,
and the radio guard is 30 ms. The model assumes independent PPS at each
tower, enough RF isolation for concurrent links, local Wi-Fi and no added
link margin. It keeps the existing 50% rolling TX ceiling, population and
protection for sensor positions. No gateway traffic is included. The trial
requires authenticated message IDs, cache expiry and deduplication. Exact
wire encoding, reboot recovery and target RAM remain to be verified.

## Busy region

Each row pools **810,576 planned DMs** across three layouts and 16 traffic
seeds. Each conversation allows six messages. A reply waits for the preceding
delivery. An unsent reply still counts as a miss. Short deadlines start when
a message becomes ready. Confirmation requires a bound recipient receipt
back at the sender before one hour from the opener. A pass applies the 99%
threshold to unrounded counts in one two-hour run. Every layout replays the
same seeds, so these are paired trials, not 48 independent regions.

| Radios and policy | DM in 10 s | DM in 30 s | Receipt in 60 s | Confirmed by close | Passes | Worst run | All six confirmed |
|---|---:|---:|---:|---:|---:|---:|---:|
| 24 control | 43.65% | 63.30% | 63.01% | 97.90% | 12/48 | 93.96% | 94.49% |
| 24 compact | 45.01% | 72.22% | 72.01% | 98.72% | 17/48 | 97.35% | 97.09% |
| 24 recovery | 45.08% | 72.20% | 72.03% | 99.27% | 37/48 | 98.48% | 97.83% |
| 24 feedback | 45.02% | 72.57% | 72.69% | 99.27% | 40/48 | 98.42% | 97.87% |
| 24 resend | 45.02% | 72.64% | 72.72% | 99.31% | 40/48 | 98.42% | 97.94% |
| 28 control | 45.98% | 74.17% | 72.57% | 98.77% | 17/48 | 97.64% | 97.26% |
| 28 compact | 47.06% | 78.40% | 78.16% | 98.76% | 20/48 | 97.36% | 97.22% |
| 28 recovery | 47.13% | 78.44% | 78.22% | 99.32% | 40/48 | 98.53% | 98.02% |
| 28 feedback | 47.11% | 78.87% | 78.86% | 99.32% | 41/48 | 98.43% | 98.02% |
| 28 resend | 47.05% | 78.82% | 78.79% | 99.37% | 41/48 | 98.50% | 98.08% |

The first eight seeds reproduce the earlier matched controls. The second
eight were selected by offered volume before delivery testing, with the
same mean of 8,443.5/h. On that fresh half alone, 24 and 28 recovery passed
21 and 22 of 24 runs. Feedback passed 22 and 23. The resend sensitivity
followed inspection of these results. It gained 304 and 389 confirmations
over feedback in the full sample while passing exactly the same runs.
The evidence does not justify its extra state for the first implementation.

| Hub route | 24 control | 24 recovery | 24 feedback | 28 control | 28 recovery | 28 feedback |
|---|---:|---:|---:|---:|---:|---:|
| Mountaintop star | 0/16 | 13/16 | 14/16 | 5/16 | 13/16 | 14/16 |
| Valley line | 6/16 | 12/16 | 13/16 | 5/16 | 14/16 | 13/16 |
| Linked towns ring | 6/16 | 12/16 | 13/16 | 7/16 | 13/16 | 14/16 |

The bitmap cases both missed on seeds 61305 and 61343 across all topologies.
The 24-radio case also missed on 61374 in the line and ring, and the
28-radio case missed on 61374 in the line. Keep these in regression tests.

### What stalled

For 24 radios, recovery reduced combined DM and receipt losses in transit
from 5,308 to 14. Blocked replies fell from 7,322 to 2,477. Of 5,945 remaining
unconfirmed plans, 2,110 got as far as the returning receipt at the sender's
tower. A further 964 DMs and 226 receipts failed before first-hop acceptance,
and 154 DMs failed at the recipient. These are the last completed stages at
the deadline, not proof of particular RF causes.

Most of the speed gain came from packing. On 24 radios, local ten-second
arrival fell from 69.44% to 69.08% with recovery, while remote arrival rose
from 4.42% to 8.57%. On 28 it went from 71.59% to 71.42% locally and from
7.02% to 10.19% remotely. The next latency test should focus on when a
destination can listen after a feeder transfer. The biggest remaining
confirmation costs are blocked replies and the last receipt downlink.

Regional tower transmit time averaged 7,328 to 7,565 radio-seconds/h on
24 radios and 7,953 to 8,067 on 28, comparing control to recovery.
Those sums span parallel radios and the full four-hour replay. They do
not measure channel occupancy in one place. The 24-radio recovery trials
queued 114,375 queries and 30,729 cached receipt responses over that full
replay population. Scheduling a query or response does not imply decoding it.
No pending tower table overflow was observed. The retry counts include
warm-up and follow-up, unlike the two scored hours of traffic.

## Groups and sensors

A regional post is eligible for its second broadcast on the **next
10-second beat** and a third on the following beat. A fourth is held until
nine beats after the third, roughly 110 seconds from the first if service
is prompt. The 60-second comparison is a measurement deadline. A grant miss,
feeder delay or queue can move the actual arrival later. In recovery, 68,558
of 70,992 second broadcasts on 24 radios followed the first within 20 seconds
and 68,363 of 70,992 did so on 28. These gaps are conditional on a second
broadcast at the same site. The listener clock below starts at creation.

| Radios and policy | 10 s | 20 s | 30 s | 60 s | 1 h | All 103 by 1 h | Routine sensors | Alarm misses |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 24 control | 5.70% | 24.02% | 39.44% | 61.26% | 99.845% | 2,643 | 97.96% | 16 |
| 24 recovery | 6.55% | 32.15% | 53.12% | 79.83% | 99.887% | 2,625 | 98.23% | 14 |
| 24 feedback | 7.04% | 32.00% | 52.16% | 80.08% | 99.885% | 2,618 | 98.27% | 13 |
| 28 control | 10.61% | 44.01% | 64.50% | 85.84% | 99.898% | 2,661 | 97.36% | 3 |
| 28 recovery | 11.31% | 47.67% | 68.34% | 87.53% | 99.888% | 2,631 | 98.32% | 7 |
| 28 feedback | 11.49% | 46.80% | 66.82% | 87.39% | 99.887% | 2,630 | 98.35% | 2 |

There were 2,958 posts, 304,674 listener opportunities, 798,720 routine
readings and 18,432 priority reports per row. Individual listener reach
and whole-group delivery answer different questions. The 28-radio feedback
trial missed 34 more listener opportunities than its control and 31 fewer
posts reached everyone. Small alarm differences provide limited evidence.
A strict guarantee of no degradation is unsupported.

## Light traffic and migration

At 691.5 DMs/h, each policy scores 16,596 planned DMs over four seeds and
three graphs. The background still includes 8,320 sensor readings, 192
alarms and 192 urgent messages per hour, weather and district and regional
traffic. All 12 runs on 24 radios passed with recovery or feedback. Feedback
confirmed 16,592 DMs (99.976%), delivered 58.54% within ten seconds and
reached 92.54% of regional listeners within a minute, 99.63% within an hour.
Only 67.23% of posts reached all 103. The matched MeshCore US and Meshtastic
MediumFast controls delivered 75.39% and 80.81% of DMs in ten seconds, with
69.76% and 77.36% confirmed. Their models allow local direct reception.
These percentages depend heavily on relay placement, background sensor load,
loss and retry assumptions. They are not measured operator delivery rates.

### A paired compatibility radio

Keep the old coverage area intact. Pair a legacy gateway radio with a
dedicated LoraCell backhaul radio at each end. Keep existing clients on
their current protocol. A local adapter could carry selected original
packets between two areas, with bounded duplicate history, one crossing,
hop limits and an explicit return path. Do not acknowledge a DM on behalf
of the far client. Avoid mirroring every flood. Keep the networks parallel
unless the gateway is explicitly enabled for a small set of routes or groups.

* MeshCore has an optional [serial bridge](https://github.com/meshcore-dev/MeshCore/blob/main/src/helpers/bridges/RS232Bridge.cpp).
  The [repeater hooks](https://github.com/meshcore-dev/MeshCore/blob/main/examples/simple_repeater/MyMesh.cpp#L559-L585)
  select receive or transmit events. [Inbound processing](https://github.com/meshcore-dev/MeshCore/blob/main/src/helpers/bridges/BridgeBase.cpp#L30-L45)
  filters duplicates and queues packets for mesh handling. A bridge-capable
  build and valid routes in both directions are necessary. Check actual
  re-emission before promising transparent DM support. The [companion's flood
  timeout estimate](https://github.com/meshcore-dev/MeshCore/blob/main/examples/companion_radio/MyMesh.cpp#L809-L818)
  is roughly 3.3 seconds for a 175 ms packet. This estimate can expire before
  the next scheduled opportunity. Direct-path estimates and app behavior vary.
* For Meshtastic, [MQTT](https://meshtastic.org/docs/configuration/module/mqtt/)
  offers per-channel uplink and downlink. It would need a private local
  broker or adapter on each side plus a selective transport between them.
  Nodes can ignore MQTT traffic. The [reliability layer](https://github.com/meshtastic/firmware/blob/master/src/mesh/ReliableRouter.cpp)
  distinguishes RF retransmission behavior from MQTT. Validate encrypted
  payload handling and native acknowledgments on the intended versions.

Using the repository's [airtime calculation](../tools/loracell_mesh.py) and
[ACK sizes](../tools/loracell_receiver.py), one 16-byte application message
with a return ACK, each aired once in one local area, costs the following.

| Legacy preset | DM + ACK bytes | Airtime per pair | 1,000 pairs/h |
|---|---:|---:|---:|
| MeshCore US, two 2-byte path entries | 42 + 12 | 257 ms | 7.14% |
| Meshtastic MediumFast | 48 + 37 | 321 ms | 8.90% |
| Meshtastic LongFast | 48 + 37 | 1,118 ms | 31.06% |

This is gross local channel use for that traffic, **not all incremental**.
An existing local transmission would already consume airtime. Replacing
several legacy relay hops may save airtime. Reinjecting duplicates spends
more. These numbers exclude discovery, retries, the trunk, interference and
other traffic. At LongFast both modeled frames exceed 400 ms individually.
Avoid that pairing if the 400 ms design limit applies to both radios.
A baseline 216-byte backhaul parcel leaves 164 bytes before adapter metadata.
Limit the first trial to short packets. Test antenna isolation and receiver
blocking during simultaneous transmissions. No gateway was implemented or
simulated in this study.

## Reproduce

Use Python 3.11 from the project root. Use fewer workers on smaller hosts.
The first eight busy seeds match the earlier study and the last eight
constitute the fresh set. Original data by Jonathan Yantis under CC BY 4.0.
The simulator and this document use MIT.

```sh
python3.11 -B tools/loracell_recovery.py --workers 12 --seeds 61305 61319 61330 61342 61343 61353 61356 61359 61374 61378 61388 61393 61395 61404 61413 61428 --per-seed docs/loracell-recovery-seeds.csv > docs/loracell-recovery.csv
python3.11 -B tools/loracell_recovery.py --workers 12 --levels eighth --seeds 1710 1711 83171 83172 --per-seed docs/loracell-recovery-light-seeds.csv > docs/loracell-recovery-light.csv
python3.11 -B -m unittest discover -s tools -p 'test_loracell*.py'
python3.11 -B sites/loracell/build.py --check
shasum -a 256 -c docs/qk-cell-v1.sha256
```

[Busy totals](loracell-recovery.csv) · [Busy runs](loracell-recovery-seeds.csv) ·
[Light totals](loracell-recovery-light.csv) · [Light runs](loracell-recovery-light-seeds.csv)
