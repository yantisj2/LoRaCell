# How far can a visitor roam on a quiet LoRaCell network?

**Keep the home address stable. Let a receiver change without moving the client’s registration.** For a full handoff, the most useful planning numbers are the time to reach home and the time the visitor will stay. A network can have a route to every operator and still miss the next opportunity to serve a moving client.

This is an offline study. The [24-site packet replay](#moving-visitors-on-the-24-site-network), [larger routing experiments](#route-scale-and-failures), [compiled queue test](#when-routing-traffic-fills-the-queue) and [field observations](#what-the-field-data-can-tell-us) have different populations. Only the first measures LoRaCell DM confirmations. No firmware, radio or public-site change is implied.

## Recommended trial policy

1. Give a household a cell under its sponsor where possible. Assign a prefix for independent administration. Install exact assignments at the sponsor and aggregate routes at regional borders. Keep unchanged prefixes silent. Rate-limit bulk synchronization before it enters the queue. Keep a path for urgent withdrawals, receipts and admission control.
2. Keep a client on its usable serving network. Consider a second receiver for the same uplink when it can listen to the right channel and time slot. Test a 6 dB advantage on two successive observations for elective moves. Bypass that wait on actual link loss. Never promote a listening receiver into a second serving authority.
3. Start with one or two visiting clients per participating quiet SR cell. Count pending seats. Cap the home and target by available history, staging and reverse-path capacity. The [R2 planning model](../loracell-controller-model.md) includes 128 bindings but funds full eight-record histories plus staging for 24 roamers. The 128 forwarding contexts are another shared limit. All three capacities require separate checks.
4. For a short trip, keep the current MR or LR attachment if it still works. Offer a new network only after verifying both directions, policy, capacity and a credible time budget. Use nearby peering points for the common case. Preserve pending work at home through brief isolation. Advertise wait when no authorized path exists. Never assume continuous service during a gap.

### How a move works

The name remains [region / home network / client](../loracell-interregion.md), encoded in 8 / 9 / 15 bits. The serving cell and temporary alias can change. The client discovers the new tower, requests admission and receives an offer after a home check. The client proves acceptance. Home commits the new binding, fences the prior generation and sends activation and release notices. The new tower activates the client only after authorization. Preserve stable DM identifiers across replay. No global per-client route update is required.

Restrict visits to explicitly authorized DMs and their matching endpoint receipts. Transit, resident-to-resident exchanges across operators, groups and sensors need separate policy. A serving change requires fresh authority. The experiments assume the authentication outcome and an independent clock at every tower.

## Moving visitors on the 24-site network

[Packet rows](packets.csv) · [Driver](../../tools/loracell_visit_replay.py) · [Original fixture](../loracell-operator.md)

The existing 28-radio ring has 352 residents, 24 already-admitted visitors, 4 core networks in 2 regions, and 32 sponsored prefixes. The same network number occurs in both regions. A single home operator anchors the visitors. Each moves among three hosting networks. There is no WAN. Each of 13 scenarios uses the same 16 seeds with matched resident and guest conversation traces. The two scored hours in each four-hour trial offer **699.19 resident and 288 visitor ordinary DMs/h** on average. There are also 7,040 routine readings, 192 alarms and 192 urgent DMs/h, plus group traffic.

Each row has 9,216 planned visitor turns and 22,374 resident turns. The one-hour deadline starts at the opener. Blocked replies count as failures. The short deadline measures proof at the sender within 180 seconds of each turn becoming ready, over all planned turns. A handoff proof and a DM receipt are different events. The setup p95 covers completed moves over all four hours. Open, skipped and late moves remain visible.

| Scenario | Visitor receipts by close | Proof in 180 s | Residents by close | Both ≥99%, seeds | Setup p95 | Skipped / scheduled |
|---|---:|---:|---:|---:|---:|---:|
| Fixed visitors | 9,216 (100%) | 97.43% | 99.95% | 16/16 | — | — |
| Hourly, 300 s overlap | 9,213 (99.97%) | 97.40% | 99.96% | 16/16 | 170 s | 0 / 1,536 |
| Every 15 min, 300 s overlap | 9,209 (99.92%) | 96.69% | 99.96% | 16/16 | 200 s | 7 / 6,144 |
| Every 5 min, 300 s overlap | 9,209 (99.92%) | 95.40% | 99.97% | 16/16 | 230 s | 457 / 18,432 |
| Hourly, no overlap, no replay | 8,799 (95.48%) | 92.74% | 99.95% | 0/16 | 170 s | 0 / 1,536 |
| Hourly, no overlap, replay | 9,213 (99.97%) | 96.90% | 99.96% | 16/16 | 180 s | 0 / 1,536 |
| Hourly, no overlap, replay and fast proof | 9,214 (99.98%) | 97.09% | 99.96% | 16/16 | 170 s | 0 / 1,536 |
| Every 120 s, 12 s overlap | 9,005 (97.71%) | 69.37% | 99.96% | 2/16 | 230 s | 15,501 / 46,080 |
| Same, fast proof | 9,062 (98.33%) | 75.34% | 99.95% | 5/16 | 210 s | 12,243 / 46,080 |
| Hourly, 15 min cut with repair | 9,213 (99.97%) | 97.37% | 99.97% | 16/16 | 180 s | 0 / 1,536 |
| Same cut, wait for repair | 9,211 (99.95%) | 96.20% | 99.97% | 16/16 | 200 s | 0 / 1,536 |
| Hourly, home isolated 15 min | 9,194 (99.76%) | 93.92% | 99.96% | 16/16 | 410 s | 0 / 1,536 |

With home replay, keep eight recent inbound DMs and receipts, eligible for 180 seconds. Allow unresolved DMs up to 900 seconds within the same bound and original expiry. This recovered **414 additional confirmations** without overlap. Activation took a median of 80 seconds. No overlap means losing the old link immediately while the target is reachable. A period with neither tower available is harder.

Fast proof returns the client's acceptance in the offer wave if both SF8 packets and 30 ms guards fit. The trunk, link budget and home exchanges are unchanged. In the two-minute stress this increased moves completed strictly before 120 seconds from **17,146 to 23,195 of 46,080 scheduled**. There were 258 and 231 unfinished moves respectively. The 120/12 s scenario corresponds to assumed 1 km spacing and 100 m overlap at 30 km/h. Coverage does not physically expire in this simulator. A pending transaction can complete late and subsequent moves may be skipped. Consequently even 98.33% overstates the case for continuous mobile service.

Over the same two-minute comparison, routine reception was 222,660 vs 222,693 of 225,280, alarms 6,142 vs 6,143 of 6,144 and group listener decodes 20,580 vs 20,577 of 20,580. These small changes do not establish non-inferiority. The cost was 1,739 vs 1,783 backhaul TX seconds/h summed over all radios. For hourly visits, periodic refresh of 32 sponsored prefixes every five minutes raised aggregate backhaul TX from 1,072 to 1,408 seconds/h with the same 9,213 visitor confirmations. This separate refresh arm uses the original operator model.

## Route scale and failures

[Namespace](prefixes.csv) · [Path trials](routes.csv) · [Admission](entry.csv) · [Control study](../../tools/loracell_region_scale.py)

The address walk encodes, decodes and selects a permitted first hop for every other network using the same short client number. At 256 regions × 512 networks, **131,071 destinations** resolve with 511 local-network and 255 foreign-region rows. At the assumed 16 B route + 64 B policy, this is **61,280 B** per border versus 10,485,680 B flat. These are incremental route and policy rows. There is no enumeration of all client identities, credentials or physical links.

An independent graph test gives each region one border, with either a ring, a three-child tree or an open square grid. It enumerates ordered region pairs with deterministic shortest authorized paths, removes the most used undirected link and recomputes ideal routes for that cut. At 64 regions a tree lost 1,998 of 4,032 pairs. The grid rerouted all 480 affected pairs and the ring all 1,026. Only 224 pairs on the grid are direct. Without authorized transit the other 3,808 are unreachable. Convergence, the control cost of distributing alternatives and simultaneous failures are outside this path test.

**How much of the network fits a five-minute move?** Per layout, 8,192 isolated requests draw uniform ordered pairs and starting phases across 16 seeds. The table requires both home round trips to fit 120 s individually and full setup to fit 300 s. This is a timing screen for a first transaction. The model continues past the timers to measure exposure. It does not time out and restart the transaction. The operational simulator can retry.

| Grid regions | One pair/beat | Two pairs/beat | Four pairs/beat | Four pairs, paths ≤4 hops only | Fraction eligible |
|---|---:|---:|---:|---:|---:|
| 16 | 17.91% | 60.24% | 94.78% | 7,526 / 7,540 (99.81%) | 92.04% |
| 64 | 5.14% | 20.64% | 47.16% | 3,335 / 3,341 (99.82%) | 40.78% |
| 256 | 1.48% | 6.18% | 15.48% | 1,072 / 1,076 (99.63%) | 13.13% |

At 64 regions, two pairs and a two-hop limit met the screen for 1,219 of 1,228 eligible moves. Only 14.99% of uniform requests qualified. Four pairs and four hops allow more visitors, but take more scheduled time. Even with four pairs, only 13.95% of requests drawn from the affected, rerouted 64-region grid paths met the screen after the cut. Use the actual detour time when opening new seats. These limits are conditional on this schedule and geography. The observed destination mix of a real operator could be much more local.

A pair is two opposite-direction SF9 parcel opportunities with four 48-byte records per 216-byte parcel. The 30 ms guard per transmission gives a maximum reserved 0.712 s/pair. Four pairs occupy **2.847 s of a ten-second beat** on a fully connected interior grid border if all are reserved. Reservation is distinct from actual TX. Matchings share no endpoints, use sequential turns and rotate between beats. Each transfer becomes available at the next beat. The model assumes interference-free reuse, one separately scheduled SR feeder every beat, home at the far border, four local contacts, four traversals, 3% independent link erasure and local loss of 10/6/10/5%. The previous-cell release is outside the critical path. There is no queue contention in this test. Reserving these turns concurrently with a busy live cell remains untested.

The separate [single-SR admission model](../loracell-peering.md) includes contention. With eight applicants and eight seats, 73 of 128 activated within five minutes on one rotating neighbor, 57 with four and 35 with eight. All eventually got in by 30 minutes. With only two seats and eight applicants, 32 of 128 got in by 30 minutes. The experiment starts after discovery. A seat ceiling and a time-to-service ceiling are different.

## When routing traffic fills the queue

[Compiled queue runs](queue.csv) · [R2 controller](../../tools/loracell_r2/controller.c)

One direction of one interconnect has a 192-entry queue. The host compiles the existing C enqueue and packing functions without changes. The wrapper supplies one probe per minute, 120 s expiry, whole-parcel retry at the next appointment, independent 3% erasures, one hour plus drain and no application traffic. This isolates queue pressure. A delivered probe is a **one-way 48-byte control record**, never a DM confirmation or a completed admission.

| 511 prefixes, one appointment per 10 s | Probes received / 960 | Updates received / offered | Mean TX s per trial | Peak queue |
|---|---:|---:|---:|---:|
| Refresh all every 5 min | 16 | 22,908 / 98,112 | 120.90 | 192 |
| Same, urgent probes | 48 | 22,876 / 98,112 | 120.90 | 192 |
| Urgent probes, shed soft refreshes at 8 queued | 960 | 21,340 / 98,112 | 117.65 | 9 |
| Changes only, one actual edit every 5 min | 960 | 192 / 192 | 8.78 | 2 |
| One cold snapshot, enqueued at once | 944 | 740 / 8,176 | 11.70 | 192 |
| Cold snapshot paced at 3 records per turn, urgent probes | 960 | 8,176 / 8,176 | 51.48 | 11 |

At most 4 × 360 = 1,440 records fit per hour before losses. Even 128 prefixes refreshing every five minutes need 1,536. At 96 prefixes the one-turn model still carried every probe and refresh in these trials. When a link only gets every second beat, 64 prefixes delivered just 14.48% of probes. The full 511-prefix refresh overload uses about 121 seconds of TX per trial. The schedule runs out of turns before it runs out of theoretical RF airtime.

The urgent lane handles records already accepted. It cannot allocate a record once the pool is full. In the bounded arm 76,772 unchanged refreshes were deliberately skipped. Never discard a withdrawal this way. The delta arm assumes preinstalled routes, durable versioning and just 12 real changes/h. It has a different offered load from refresh. Keep a protected path for withdrawals and reconcile missing generations. The study does not model version reconciliation or credential distribution.

Cold bursts dropped 5,104 updates at admission and expired 2,332 more. Pacing completed all 511 in 1,710–1,720 seconds per seed. At one turn every 40 seconds the paced source still had 241 unsent records per seed after an hour. Preserve a valid local snapshot over restart. Stop fresh roaming while authority is uncertain. Load recovery cannot depend on flooding a whole registry over the air.

## What the field data can tell us

[MeshCore drive reports and mobility studies](mobility-evidence.md) · [Aggregate replay](gateways.json) · [Trace analysis](../../tools/loracell_gateway_trace.py)

MeshCore reports show that a vehicle can hear several repeaters or lose coverage altogether. We found no public, representative population of complete MeshCore trips with known attempts and bidirectional responses. A change in a flood path does not establish that anyone moved.

For an empirical receiver test, this study uses **Aernouts, Berkvens, Van Vlaenderen and Weyn**, [Sigfox and LoRaWAN Datasets for Fingerprint Localization in Large Urban and Rural Areas](https://doi.org/10.5281/zenodo.3904158), 2019 Antwerp JSON, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Adaptation by Jonathan Yantis. Only aggregated counters are included. The input has 130,430 received LoRaWAN records from 23 radio identifiers. This is a separate corpus from the published 15-radio subset discussed in the evidence note.

For each research radio, order records by earliest gateway timestamp. Reset on counter discontinuities or interarrival times outside 20–45 s. The 105,844 remaining pairs cover 930.64 observed device-hours. Choose using the first reception and earlier history only. Score whether the selected receiver heard the next uplink. For 81,946 valid four-observation windows also freeze that selection across the next three. Ties use a deterministic gateway order. A missing current receiver allows immediate reselection on the next successful observation.

| Selection for the next uplink | Primary changes / observed h | Next heard | Three consecutive heard without reselection |
|---|---:|---:|---:|
| Highest RSSI | 31.99 | 90,451 (85.46%) | 74.47% |
| Switch on a 6 dB advantage | 20.58 | 91,263 (86.22%) | 75.47% |
| Require the same challenger twice at +6 dB | 16.84 | 91,074 (86.05%) | 75.26% |
| Hold while heard | 16.13 | 90,830 (85.81%) | 74.83% |
| Hold up to two listeners | 16.14 | 96,962 (91.61%) | 84.32% |

The two-observation rule reduced primary changes by 47.36% relative to strongest alone. A second receiver would have been requested on 74,276 occasions. The pair changed membership 55,721 times. Avoid a home transaction for every extra listener. In 6,332 pairs the receiver sets were disjoint. No selection limited to the previous set could recover that step. With a wider 10–60 s filter, next-heard shares were 85.24%, 85.87% and 91.48% for strongest, two observations and two listeners.

GPS displacement over each interval is a rough sensitivity split. Mark HDOP above 2 or computed speed above 120 km/h uncertain. The 30–120 km/h band has only 2,073 pairs, of which 443 are disjoint. The same three policies reached 68.11%, 66.91% and 75.30%. Do not apply the slow-mover result unconditionally to a vehicle. Even the 0–4 km/h band changed strongest receiver 27.38 times per observed hour. Fading and receiver sampling can look like movement.

The trace contains successful receptions only. It excludes entirely unheard packets and observation gaps. The results cannot measure packet delivery, actual session churn, guaranteed simultaneous reception, reciprocal downlinks or application confirmations. A spare receiver costs listening time, channel coordination and possibly forwarding airtime. The replay gives it no extra gain or traffic model.

### What happens in prolonged weak coverage?

[Exposure results](exposure.csv) replace local losses only on one dedicated inter-region hop plus a feeder, with no competition. Use the [DaRe car fit, §5.3](https://pure.tudelft.nl/ws/portalfiles/portal/112888934/DaRe_Data_Recovery_Through_Application_Layer_Coding_for_LoRaWAN.pdf#page=9) for a deliberately severe stress. Every 15 seconds, switch good to bad with probability 0.25 and bad to good with probability 0.21. Bad loss is 85%. Start in equilibrium with random phase and advance through idle periods. Holding the same state for both directions is a sensitivity assumption. A comparison uses the same 46.20% marginal loss independently.

| Access assumption | Setup ≤180 s / 8,192 | Setup ≤300 s / 8,192 |
|---|---:|---:|
| Baseline | 8,191 | 8,192 |
| 30% downlink loss | 8,162 | 8,192 |
| Independent severe loss | 7,111 | 8,191 |
| Correlated severe loss | 4,965 | 7,922 |

These numbers stress a control clock, separate from the packet replay. Regional propagation, credential expiry, downlink asymmetry and simultaneous fading across sites need local measurements. Consecutive observations and simulated retries are correlated. All percentages here are descriptive for the stated workloads.

## Reproduce

Run from the project root with Python 3.11 and a C11 compiler. The first command generates five CSVs. The second produces 208 packet rows with matched seeds and requires more time. The optional third analysis needs the public [2019 JSON file](https://zenodo.org/records/3904158/files/lorawan_antwerp_2019_dataset.json.txt?download=1) under the supplied local filename. The loader validates the file digest. No radio, private service or credentials are involved.

```sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/visits.XXXXXXXX)
python3.11 -B tools/loracell_region_scale.py "$out/control"
python3.11 -B tools/loracell_visit_replay.py "$out/packets.csv" --workers 8
python3.11 -B tools/loracell_gateway_trace.py artifacts/local/lorawan_antwerp_2019_dataset.json.txt > "$out/gateways.json"
python3.11 -B -m unittest discover -s tools -p 'test_loracell_region_scale.py'
```

Sum numerator and denominator counts across seeds before dividing. In packets.csv, join on seed, resident_trace and guest_trace. For motion deadlines, use moves + skipped as the denominator and count qualifying setup_seconds. For path trials, timely is the joint timing screen, admitN is the sample within N hops and safeN the subset passing both clocks. The repaired-only rows are drawn from reroutable affected paths, after convergence. For queue snapshots count source backlog, rejected and expired updates. The existing scheduler can break ties differently between runs. See [known verification limits](../loracell-simulator-verification.md).

Original simulation data and aggregate adaptations © 2026 Jonathan Yantis, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Code and study text use MIT. Third-party publications retain their own terms.
