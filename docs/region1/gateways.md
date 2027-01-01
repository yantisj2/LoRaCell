# LoRaCell 2G (TDMA) · Extending MeshCore and Meshtastic networks

[Private network results and commands](region1.md) · [Gateway model](../capacity/compatibility.md) · [Expansion code](../../tools/loracell_region1_upgrade.py)

**Upgrade the constrained path first.** Start with a matching gateway at each end. Keep existing handsets and the local channel. If the middle tower runs out of turns, move one route onto a dedicated radio there. Check receiver isolation before adding capacity.

The [ad hoc datasheet](../../ADHOCNET.md) summarizes current planning points.
With one branch on each side, LoRaCell 2G now uses a
[coordinated calendar](coordination.md) with one-beat gateway feedback.
Single-branch and trunk-only tests keep their original schedules.

## What can pair?

| End A | End B | Result |
|---|---|---|
| MeshCore | MeshCore | One approved raw MeshCore service |
| Meshtastic | Meshtastic | One approved raw Meshtastic service |
| MeshCore | Meshtastic | No automatic forwarding between protocols |
| Both, on separate radios | Both, on separate radios | Two separate subscriptions can share a scheduled LoRaCell link |

The paired sites must have current authority, the same permitted service and distinct verified RF footprints. A single gateway and two covering the same footprint stay listen-only. An application gateway would need an explicit cross-protocol mapping. The tunnel never translates addresses or acknowledges on behalf of a handset.

In the Region 1 commissioning replay, the initial pair, one additional branch and two branches each installed in **128/128** starts. The respective median times were **70, 150 and 260 seconds** after the first tower was ready. The 95th percentiles were 115, 265 and 390 seconds. This test uses the same two-way road geometry with 128 randomized admission sequences. It checks that each requested attachment exists before the separate traffic study. Local Wi-Fi configuration tests cover role assignment, required authorization and PPS, interface shutdown and restoration.

## Keep existing handsets

The following pair, ring and hub comparisons assume radio isolation. [Route counters](data/routes.csv) · [Hub counters](data/hub-summary.csv)

These are **60-second DM receipts** at the originating handset, pooled across four seeds. The columns count radios per upgraded site, including one fixed legacy radio. On a two-radio site, native access and trunk traffic share the second radio. A third radio separates those functions. A fourth adds a second trunk. The existing reference uses its original shared-channel relays.

| Layout | Cross-site DMs/h | Service | Existing | Two | Three | Four |
|---|---:|---|---:|---:|---:|---:|
| Pair | 1,154 | MeshCore | 35.02% | 97.92% | 98.07% | 98.03% |
| Pair | 1,154 | Meshtastic | 47.90% | 86.84% | 86.33% | 86.47% |
| Pair | 2,333 | MeshCore | 6.99% | 97.24% | 97.47% | 97.48% |
| Pair | 2,333 | Meshtastic | 14.57% | 83.50% | 84.27% | 84.48% |
| Four-site ring | 4,641 | MeshCore | 3.39% | 93.99% | 95.84% | 96.83% |
| Four-site ring | 4,641 | Meshtastic | 5.99% | 60.42% | 69.33% | 83.22% |

The three workloads offered 9,231, 18,663 and 37,131 remote originals per configuration. The busiest two-radio pair delivered 99.48% of MeshCore and 99.89% of Meshtastic DMs to recipients. The lower receipt percentages show why measuring only gateway arrival would overstate reliability. The ring benefited more from extra trunks. Group reception per intended listener increased from 80.29% to 83.50% for MeshCore and 61.39% to 81.96% for Meshtastic between two and four radios.

**These reference networks are deliberately saturated.** They represent this simulator's shared-channel topology, retries, collisions and hidden terminals. They do not establish typical performance on installed networks. The upgraded path replaces the legacy inter-site route. Running both routes together could create duplicate traffic.

### One extra radio at the busy hub

In a three-site line, one legacy board and one LoRaCell trunk at each site require six radios. The seventh radio goes **only at the middle site**, so each direction has its own trunk. Both compare 27,799 cross-site DMs, approximately 3,475/h, with legacy groups and local traffic and no native handsets.

| Service | Six radios, 60s receipts | Seven radios, 60s receipts | Receipts in 10s, six → seven | Queue overflows, six → seven |
|---|---:|---:|---:|---:|
| MeshCore | 96.24% | 97.30% | 77.15% → 86.96% | 272 → 0 |
| Meshtastic | 67.24% | 83.28% | 19.71% → 75.97% | 36,512 → 0 |

Overflow counts include attempts, group copies and response traffic throughout the simulated interval. They are not counts of distinct lost messages.

### Two legacy services at once

At each site, give MeshCore and Meshtastic separate gateway boards and separate fixed channels. Alternate duplex exchanges on one LoRaCell trunk, or give each service its own trunk. This case carries legacy traffic only. It assumes sufficient isolation among all co-located receivers. No raw packet can cross the service boundary.

| Traffic on the same pair | One shared trunk, 3 radios/site | Two trunks, 4 radios/site |
|---|---:|---:|
| MeshCore at 2,333 DMs/h | 97.04% | 97.44% |
| Meshtastic at 2,320 DMs/h | 75.15% | 84.75% |

At 1,154 and 1,157 DMs/h respectively, the shared trunk returned 98.20% and 86.45% of receipts with zero queue overflows. At the higher load the dedicated trunk eliminated 12,193 Meshtastic queue overflows. Only add that radio where it can relieve contention.

## Add native coverage one branch at a time

```text
native C  ── feeder ──  gateway A  ── LoRaCell trunk ──  gateway B  ── feeder ──  native D
                        legacy A                           legacy B
```

**Current two-branch schedule.** With three radios at each gateway,
the matched four-seed runs returned 16,768/18,663 MeshCore and
13,008/18,663 Meshtastic receipts within 60 s. All 2,358 native DMs
per protocol returned receipts. Sensors delivered 4,680/4,680 and
4,679/4,680 reports, respectively. The calendar accounts for receiver
blocking by co-located transmitters. See the [full radio splits](data/extensions.csv)
and [24-seed validation](coordination.md#validation-at-the-busiest-load).

### Earlier feeder comparison

Use `--compare-early` to replay this control. The following table assumes
radio isolation and one attempt per sensor hop.

Each added branch has one radio. No legacy clients move or disappear. Native conversations use both new branches when both are present. All cases below retain about 2,333 legacy cross-site DMs/h and add 979 native originals/h across the pair. The native mix is 2,358 DMs, 4,680 samples and 792 alerts in eight measured hours per arm. Legacy columns report 60-second receipts. Native columns report **delivery** within ten seconds and **confirmation** within 180 seconds.

| Native sites added | Radios per gateway | MeshCore receipts | Meshtastic receipts | Native DM ≤10s | Native receipts |
|---|---:|---:|---:|---:|---:|
| None | 3 | 97.36% | 83.86% | 89.23% | 100% |
| One | 3 | 97.48% | 84.03% | 86.39% | 100% |
| Two | 2 | 96.16% | 77.89% | 82.87% | 100% |
| Two | 3 | 97.37% | 83.86% | 82.87% | 100% |
| Two | 4 | 97.45% | 84.34% | 82.87% | 100% |

**Put the feeder uplink early and the downlink late.** With two branches and three radios per gateway, adjacent feeder turns delivered 31/2,358 native DMs within ten seconds. Moving the return turn from 1.243 to 4.577 seconds into each five-second beat raised that to 1,954/2,358 with exactly the same turn count. On a mixed board those turns replace trunk opportunities. With a dedicated trunk they use otherwise free access-board time. Legacy receipts changed from 97.48% to 97.37% for MeshCore and 84.34% to 83.86% for Meshtastic. The schedule changes latency and has a small measured cost in this comparison.

**The earlier schedule lost readings on additional hops.** All 792 alerts reached their destinations with endpoint retries. Routine one-shot samples fell from 4,280/4,680 without branches to 3,967/4,680 with two. With severe receiver blanking while the other radio transmits, the lighter native mix and two branches returned just 380/393 native receipts alongside MeshCore and 363/393 alongside Meshtastic. The isolated-radio numbers are conditional. Prioritize an isolation test before field deployment.

## Method and limits

- Use the [replay commands](region1.md#reproduce). The upgrade study uses seeds 61305, 61319, 61330 and 61342, with a two-hour measured window inside each four-hour run. There are 240 direct and ring trials, 72 hub trials, 24 two-service comparisons and 768 extension trials. Original traffic is matched across radio counts. The two legacy services use independently timed workload seeds in the simultaneous case.
- Each legacy site has 24 clients. The event case assigns 96 DMs, 16 group posts and three beacons per client-hour. About half the DMs are local. Each gateway uses the existing MeshCore US or Meshtastic MediumFast model, short local Wi-Fi, a six-byte tunnel label and best-effort LoRa forwarding. Endpoints can retry. There is no internet link, bridge-generated receipt or added tunnel retry.
- Native offers are about one or six per 19 legacy cross-site DM and group originals. Comparisons with the existing route retain the legacy workload. Only the upgraded path carries native traffic. The lightweight native model uses SF7 access, SF9 links, 3% random frame loss and a ten-second grant across two five-second service beats. It has a dedicated timetable and different loss and retry assumptions from the single-radio Region 1 stress test.
- In summary CSVs, `copies` controls native load, `leaves` counts new sites, `late` selects the later feeder downlink and `blank` enables the receiver-blocking sensitivity. Each row pools the original denominators. Repeated native traces across protocol arms do not increase the independent sample size.

Simulation data © 2027 Jonathan Yantis, CC BY 4.0. Code and documentation MIT.
