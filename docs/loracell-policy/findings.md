# Which roaming policies protect DM receipts?

**Keep home authorization as the default.** In this 24-site network, five-minute stays cleared 99% pooled visitor confirmation at both traffic levels. Ten to fifteen minutes gave more margin. For a vehicle passing through small cells, keep a usable wide-area attachment and try a second receiver before changing ownership. Delegate locally only for an authorized trip with a slow path home or a credible risk of isolation.

These are offline experiments. Only the first measures end-to-end LoRaCell DMs. The other four isolate route setup, vehicle admission, receiver choice and queue recovery. They do not jointly establish a deployment limit. The [previous study](../loracell-mobility/findings.md) covers address scale and the evidence for the original assumptions.

## How long does the visitor stay?

[Confirmation counts](confirmations.csv) · [Experimental driver](../../tools/loracell_anchor.py)

The table holds the old and new coverage overlap at 12 s for 2–15 minute stays. The hourly reference uses 300 s overlap. The existing home-authorized fast proof is the control throughout. Light load offers 987 ordinary DMs/h, busy load 7,281. Each row pools 9,216 planned visitor DMs across 16 seeds. An eventual receipt must return to the sender within one hour of the conversation opener. “Both” counts seeds clearing 99% for residents and visitors separately. Timely moves count activations before the next scheduled move.

| Stay | Load | Visitor receipts | Complete dialogues | Confirmed in 180 s | Resident receipts | Both ≥99% | Timely moves |
|---|---|---:|---:|---:|---:|---:|---:|
| 2 min | Light | 9,062 (98.33%) | 92.90% | 75.34% | 99.95% | 5/16 | 50.34% |
| 2 min | Busy | 9,027 (97.95%) | 91.02% | 68.89% | 99.64% | 3/16 | 49.17% |
| 3 min | Light | 9,119 (98.95%) | 94.66% | 82.20% | 99.96% | 8/16 | 81.97% |
| 3 min | Busy | 9,127 (99.03%) | 95.38% | 77.69% | 99.64% | 10/16 | 81.85% |
| 5 min | Light | 9,172 (99.52%) | 97.20% | 89.12% | 99.92% | 15/16 | 95.70% |
| 5 min | Busy | 9,160 (99.39%) | 96.68% | 83.89% | 99.62% | 11/16 | 95.44% |
| 10 min | Light | 9,199 (99.82%) | 98.89% | 94.48% | 99.94% | 15/16 | 98.94% |
| 10 min | Busy | 9,202 (99.85%) | 99.15% | 90.73% | 99.59% | 15/16 | 99.09% |
| 15 min | Light | 9,206 (99.89%) | 99.35% | 95.66% | 99.96% | 15/16 | 99.17% |
| 15 min | Busy | 9,197 (99.79%) | 98.96% | 91.95% | 99.60% | 16/16 | 99.37% |
| 60 min | Light | 9,214 (99.98%) | 99.87% | 97.11% | 99.96% | 16/16 | 99.61% |

**Most missing confirmations were for messages that arrived.** In the five-minute busy case, recipients got 9,210 of 9,216 turns. Only 9,160 receipts returned by close. This leaves six undelivered or blocked turns and 50 delivered without timely proof. With two-minute visits at the same load those counts were 56 and 133. The next experiment should retain a bounded list of pending receipt IDs across a move and replay the still-valid proofs after activation. Compare against duplicate DM replay and charge each extra hop.

At ten minutes under busy load, visitor receipts cleared 99% in all 16 runs. Residents missed in seed 61378 at 13,715/13,890. In the ten- and fifteen-minute light cases, seed 61305 delivered all 576 visitor DMs but returned 570 receipts, one below the threshold. Treat 10–15 minutes as a planning range for a voluntary move. Do not force a client to wait after losing its usable link. None of these figures guarantee continuous access or universal 99% service.

## What can stay local?

The [packet model](../../tools/loracell_anchor.py) uses the [operator fixture](../loracell-operator.md). A 28-radio ring connects four dual-radio medium-range (MR) cores, four short-range (SR) towns and sixteen SR extenders. Every site has a clock. Inter-site links use LoRa and co-located radios use the local Wi-Fi model. Four core networks in two regions sponsor 32 smaller networks. There are 352 residents and 24 visitors, initially two on each of twelve extenders. Visitors move among three hosts, retain their 8/9/15-bit home address and have permission for DMs and receipts only.

| Policy | Initial offer authorized by | Binding committed by | Inbound visitor traffic |
|---|---|---|---|
| Home | Home hub 3 | Home | Home → serving network |
| Offer | Target’s parent | Home | Same as home |
| Anchor | Delegated hub 1 | Hub 1 | Home → hub 2 → hub 1 → serving network |
| Combined | Target’s parent | Hub 1 | Same as anchor |

All use the same SF8 offer and proof in one available wave, with 30 ms guards. An offer cannot activate the client. One authority changes the binding generation, issues a release, and replays eligible inbound work from an eight-record history. Recent traffic remains eligible for 180 s and unresolved DMs for up to 900 s, subject to expiry. With delegation, outbound traffic returns directly. The delegate cannot silently mark an unresolved message confirmed when only home saw its proof. This charges extra forwarding and possible replay. It assumes one trusted, exclusive delegation already valid throughout the four-hour run. The separate trip test below charges refreshes. Neither simulates credential exchange or competing authority transfers.

### Two-minute visits

Each result pools 16 matched runs. Receipt percentages include every planned visitor turn. The third column is a sender receipt within 180 s of that turn becoming ready. The fourth is completed setup strictly before the next scheduled move, out of 46,080 opportunities. Backhaul is aggregate transmitter seconds per simulation hour across radios, including retries and status. Several radios can transmit concurrently.

| Scenario and policy | Confirmed | Confirmed in 180 s | Timely moves | Backhaul TX s/h | Both ≥99% |
|---|---:|---:|---:|---:|---:|
| Light, home | 98.33% | 75.34% | 50.34% | 1,783 | 5/16 |
| Light, offer | 98.13% | 75.40% | 53.72% | 1,605 | 1/16 |
| Light, anchor | 98.00% | 72.36% | 52.29% | 1,596 | 3/16 |
| Light, combined | 98.05% | 73.58% | 54.79% | 1,506 | 2/16 |
| Busy, home | 97.95% | 68.89% | 49.17% | 2,642 | 3/16 |
| Busy, offer | 97.66% | 70.95% | 53.32% | 2,526 | 0/16 |
| Busy, anchor | 97.11% | 66.80% | 49.59% | 2,447 | 1/16 |
| Busy, combined | 97.87% | 67.98% | 53.27% | 2,404 | 1/16 |
| Cut, home | 98.22% | 74.39% | 49.74% | 1,792 | 5/16 |
| Cut, offer | 98.16% | 75.39% | 53.55% | 1,614 | 3/16 |
| Cut, anchor | 97.85% | 71.80% | 52.41% | 1,598 | 1/16 |
| Cut, combined | 97.61% | 73.19% | 55.06% | 1,506 | 3/16 |
| Isolation, home | 96.45% | 71.21% | 46.49% | 1,729 | 0/16 |
| Isolation, offer | 96.78% | 71.73% | 50.16% | 1,566 | 0/16 |
| Isolation, anchor | 98.17% | 69.59% | 52.56% | 1,589 | 2/16 |
| Isolation, combined | 97.83% | 70.52% | 54.96% | 1,497 | 1/16 |

The offer saved about 10% of total backhaul TX in the light healthy case. It improved delivery to the recipient in 60 s from 51.35% to 53.59%, while losing 18 eventual receipts. The combined policy saved 15.5% and finished 2,053 more moves on time, while losing 26 receipts. A shortcut in registration alone does not solve a moving recipient’s return path.

Cut removes the 0–3 link for 15 minutes with authorized repair after 60 s. Isolation breaks both home links for 15 minutes. Delegation let visited networks continue admitting during isolation. Under isolation the anchor recovered 158 more eventual confirmations than home, yet fewer made the three-minute deadline. The conversations still needed contact with home. Results include the whole scored window, including recovery.

The busy two-minute policies spanned 99.61–99.64% resident confirmations, 98.52–98.55% routine collection and 99.84–99.87% group listener decodes. All four delivered 6,142/6,144 alarms before expiry. These descriptive differences cannot establish non-inferiority. Keep the existing protected service classes.

### Reading the denominators

The 512 four-hour runs score conversation openers in the middle two hours. A confirmation requires the recipient’s receipt back at the sender before one hour from the six-turn conversation opener. Unsent replies count as failures. A completed conversation requires all six. Each case offers 9,216 visitor turns and 22,374 or 223,788 resident turns across seeds. Routine samples (225,280), alarms (6,144), 20,580 resident group listener opportunities and urgent DMs also consume capacity. The ordinary DM rates exclude them. Radio TX and setup counts cover all four hours.

**A planned move is not a hard departure in this packet fixture.** An unfinished move can complete late and skip the next request. The two-minute light home case skipped 12,243 scheduled moves. All 16 controls matched the preceding drive_quick rows on every shared field except the case name. Late completions, open moves and skips all miss the before-next metric. Receipt rates describe intermittent service with queued traffic, not a continuously reachable traveler. The bounded trip and corridor tests enforce departures and measure service time. Do not multiply their rates together.

## When the home network is far away

[Bounded-visit results](visits.csv) · [Trip model](../../tools/loracell_trip.py)

Each configuration replays 512 one-hour trips. A traveler moves to a neighboring region within a 3×3 district on an open grid. Its sponsor is central and home is outside the district. This test requires authorization and activation strictly before departure. Usable time is the remaining authorized time over the full trip, including missed visits. **A successful five-minute visit may give only seconds of service.**

| Regions | Pairs per beat | Stay | Policy | Stops with service | Usable time |
|---:|---:|---:|---|---:|---:|
| 16 | 4 | 5 min | Home | 94.32% | 33.57% |
| 64 | 4 | 5 min | Home | 47.30% | 13.12% |
| 64 | 4 | 5 min | Local offer | 51.24% | 26.00% |
| 64 | 4 | 5 min | Delegate for 15 min on arrival | 98.89% | 55.20% |
| 64 | 4 | 5 min | Delegate for 30 min in advance | 100% | 67.03% |
| 64 | 2 | 5 min | Same advance policy | 89.63% | 56.08% |
| 256 | 4 | 5 min | Same advance policy | 79.20% | 53.04% |
| 64 | 4 | 2 min | Same advance policy | 84.50% | 18.10% |

In the 64-region, four-pair, five-minute case, advance 15/30/60-minute terms gave identical service and required 121.5/100.1/89.4 setup and lease hop attempts per trip. A 30-minute term saves 17.6% vs 15 minutes. Extending to 60 minutes saves another 10.7% while doubling the time before expiration if isolated. Trial 30 minutes for known itineraries under explicit policy. Keep unknown arrivals on home authorization. Do not advertise universal roaming across 256 regions. The round trip to obtain the delegation can itself fail.

The test uses 16 seeds starting at 73000, 32 trips per seed and 12 or 30 stops per trip. Each 10 s beat permits two or four pairs of opposite-direction turns on the [scheduled border grid](../loracell-mobility/findings.md). A four-pair allocation reserves up to 2.847 s at a fully connected border with full parcels and guards. One hop becomes usable next beat, with independent 3% erasure. A separate SR feeder runs each beat. Local request, offer, fast proof and activation have 10/6/10/5% loss. Each check and commit has a 120 s limit. The sponsor can ask home five minutes ahead for one exclusive term. A missed grant gives no service for that term. The local offer still needs an authorized commit. Paths are isolated, with separately available request and renewal turns, no concurrent load, release traffic or emergency revocation protocol. This is an optimistic timing test.

## Vehicles and groups

[Corridor results](groups.csv) · [Moving-group model](../../tools/loracell_corridor.py)

The one-hour synthetic corridor repeats MR sites every 3 km, long-range (LR) sites every 9 km and 120 m wide SR pockets every kilometer. A group starts within 300 m. The table uses 20% overlap on MR and LR and a new randomized order for simultaneous applicants each beat. Percentages measure usable rider time, excluding local exchange beats. The ledger includes zero overlap and fixed rotation.

| Riders | km/h | Chase visible SR from MR | Two observations before SR | MR only | LR only | LR first with MR overflow |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 30 | 75.59% | 80.26% | 84.36% | 93.49% | 93.49% |
| 4 | 30 | 61.69% | 63.23% | 65.86% | 89.91% | 89.91% |
| 8 | 30 | 32.86% | 34.01% | 34.97% | 46.59% | 76.30% |
| 12 | 30 | 22.69% | 23.43% | 23.98% | 31.45% | 52.45% |
| 8 | 80 | 8.28% | 9.26% | 9.26% | 35.12% | 42.23% |

Even a perfect transaction needs seven 10 s beats here. Passing an SR pocket takes 14.4 s at 30 km/h and 5.4 s at 80 km/h. No SR attempt activated. Keep the current wide-area tier at boundaries if possible. Offer LR for long stays in coverage, then MR when LR fills. Cap pending plus active visitor seats independently of message load.

Arbitration matters. For 12 riders at 30 km/h on both tiers, 22 of 192 rider-hours got no service with fixed rotation versus one with randomized ordering, although mean availability changed only from 52.26% to 52.45%. With 16 riders at that speed, exclusions went from one to two. Neither policy guarantees fairness. These are modeled admission orders with no random-access collision cost.

Across 16 seeds starting at 75000, the same initial positions and per-rider, per-beat, per-step errors apply to each plan. Each site accepts one new intent every 30 s, then serves the oldest admitted request one leg per beat. Local offer and proof share a wave. A new commitment retires the old binding. Departure or 300 s pending expires the attempt. Seats are 16 SR, 8 MR, 4 LR. The SR pocket always has at least 6 dB stronger RSSI. Each rider considers it at most once per pass. The plans charge SF8/9/10 access, SF9 feeder and 30 ms guards with the trip model’s loss assumptions. Site opportunities are independent, with a preauthorized one-hop authority. There is no propagation model, extra link margin, shared hub queue or background traffic. The distances are scenario inputs.

## Listening without changing ownership

[Receiver replay](listening.json) · [Listener model](../../tools/loracell_listening.py) · [What the MeshCore reports establish](../loracell-mobility/mobility-evidence.md)

The public [Antwerp 2019 vehicle data](https://doi.org/10.5281/zenodo.3904158) contain 130,430 successfully received LoRaWAN uplinks. Use only 105,844 consecutive-counter pairs recorded 20–45 s apart. Reset on gaps. Choose the primary and any helper from the earlier reception before scoring the next one. An eligible neighboring tower only listens and forwards. It gains no right to serve the device.

| Rule | Next recorded uplink heard | Primary changes per observed hour | Extra listens | Additional receptions | Duplicate receptions |
|---|---:|---:|---:|---:|---:|
| Strongest | 85.46% | 32.0 | 0 | 0 | 0 |
| Hold until missing | 85.81% | 16.1 | 0 | 0 | 0 |
| Two observations ≥6 dB better | 86.05% | 16.8 | 0 | 0 | 0 |
| Same + close helper available half the time | 88.36% | 16.8 | 19,210 | 2,447 | 9,532 |
| Same + close helper whenever eligible | 90.67% | 16.8 | 38,518 | 4,892 | 19,043 |
| Same + best available helper regardless of margin | 91.61% | 16.8 | 74,276 | 5,887 | 39,015 |

For a voluntary change, the same challenger must beat the primary twice. On disappearance, choose the strongest observed receiver immediately. A close helper is the strongest other receiver no more than 6 dB weaker, including a stronger one. It preserved 83.1% of the incremental receptions on 51.9% of the helper assignments. Forwarding every helper reception as one standalone 48-byte SF9 hop would cost 3.33 TX seconds per observed radio-hour vs 6.24 without the margin. Filter duplicates by message ID where possible. These costs exclude feedback, listening energy, contention, retries and subsequent hops. The half-availability sensitivity uses seed 72400.

Most pairs (87,872) show displacement consistent with ≤4 km/h. For the 2,073 pairs at 30–120 km/h the strongest choice scored 68.11%, the two-observation rule 66.91%, and that rule plus close listening 74.34%. The gain from a stable primary alone does not carry over to that subset. The trace omits transmissions heard nowhere and assumes visibility of the receiver set for future selection. It cannot measure MeshCore roaming, reciprocal downlinks, absolute packet delivery or LoRaCell confirmations.

## Restart without flooding the link

[Reconnect results](restarts.csv) · [Recovery driver](../../tools/loracell_route_recovery.py) · [Compiled C queue](../../tools/loracell_r2/controller.c)

In 64 matched runs per case, a remote peer has 511 foreign prefixes and must apply 24 withdrawals at reconnect. Also offered are 12 live edits and 60 urgent one-way probes per hour. The existing 192-record C queue accepts and packs the traffic. The Python driver applies generations, drops expired work, retries lost parcels at the next opportunity, and checks table equality. Each turn permits one SF9 parcel containing up to four 48-byte records. Expiry is 120 s and link loss is 3%. This experiment has no application traffic.

| One turn per 40 s | Prefixes withdrawn / 1,536 | Probes received / 3,840 | Tables current at end / 64 | Peak queued |
|---|---:|---:|---:|---:|
| Full snapshot first | 0 | 3,776 | 0 | 192 |
| Valid prior table + individual withdrawals | 614 | 3,840 | 0 | 25 |
| Cold, paced snapshot + two withdrawal maps | 1,536 | 3,839 | 0 | 10 |
| Valid prior table + two withdrawal maps | 1,536 | 3,840 | 64 | 3 |

The last case first caught up within 50 s in every trial. At one turn per 20 s, individual withdrawal records applied only 1,348/1,536. With a cold table and maps, pacing up to three snapshot records per opportunity after withdrawals landed restored all 64 tables within 1,720 s with 10 s turns or 3,410 s with 20 s turns. At 40 s, 15,755 snapshot records across 64 trials remained unsent after an hour. The source stopped adding bulk work at one hour and the queue drained for four minutes. Keeping the table matters more than increasing queue depth.

These proposed maps encode **withdrawals only**. An agreed, versioned ordering maps each foreign prefix to one of 511 bits across two 32-byte payloads. Reject the unused bit. Allow 16 bytes per record for scope and control metadata, assuming the existing authenticated envelope. A stale snapshot cannot undo a newer withdrawal. Assumptions include one authority, a shared version and a validated prior table where indicated. Block new visits when state is uncertain. The simulator knows which hops succeeded and checks the table against the expected state. There is no implemented wire format, durable storage, generation reconciliation or measured radio recovery. Seeds 74000–74063 also test four simultaneous withdrawals.

## Reproduce

Use Python 3.11 and a C11 compiler at the repository root. The [aggregation tool](../../tools/loracell_policy_results.py) checks complete seed sets, trace matches by load, count conservation and the expected case matrix before pooling. It rejects partial runs. Original matched packet seeds are listed in [the operator fixture](../../tools/loracell_operator.py). The three packet commands run 320, 128 and 64 trials respectively. Use fewer workers to reduce memory use.

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/roaming.XXXXXXXX)
python3.11 -B tools/loracell_anchor.py "$out/packet.csv" --workers 8 --profiles hour drive cut isolated busy
python3.11 -B tools/loracell_anchor.py "$out/boundary.csv" --workers 8 --profiles three five busy3 busy5 --options home offer
python3.11 -B tools/loracell_anchor.py "$out/longer.csv" --workers 8 --profiles ten fifteen busy10 busy15 --options home
python3.11 -B tools/loracell_trip.py "$out/trip.csv"
python3.11 -B tools/loracell_corridor.py "$out/corridor.csv"
python3.11 -B tools/loracell_route_recovery.py "$out/recovery.csv"
python3.11 -B tools/loracell_policy_results.py "$out" "$out/summary"
python3.11 -B -m unittest discover -s tools -p 'test_loracell_mobility_policy.py'
~~~

For the optional listener replay, place [the original JSON](https://zenodo.org/records/3904158/files/lorawan_antwerp_2019_dataset.json.txt?download=1) in artifacts/local. The loader checks the digest and writes aggregates only.

~~~sh
python3.11 -B tools/loracell_listening.py artifacts/local/lorawan_antwerp_2019_dataset.json.txt "$out/listening.json"
~~~

Use the summed counters in the linked tables. For confirmations divide guest_verified and resident_verified by their respective planned counts. For complete conversations divide guest_complete by guest_planned/6. For trips divide active by visits and usable by total_beats. For groups divide usable by beats and excluded by group × runs. For restarts every is the number of ten-second beats between turns. Counts from successive readings, replies and retries are correlated. See [verification limits](../loracell-simulator-verification.md).

Original data and aggregate adaptations © 2026 Jonathan Yantis under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Study text and code use MIT. Vehicle data by Michiel Aernouts, Rafael Berkvens, Koen Van Vlaenderen and Maarten Weyn, [Zenodo 3904158](https://doi.org/10.5281/zenodo.3904158), CC BY 4.0. Derived listener statistics only. No device tracks or identifiers are included.
