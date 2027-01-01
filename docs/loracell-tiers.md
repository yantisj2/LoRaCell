# LoRaCell 2G (TDMA) · Two-tier regional network

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

**QK-TDMA candidate · Offline experiment**  
Jonathan Yantis · MIT · [Simulation data](loracell-tiers.csv) CC BY 4.0

**Start with four high sites in a ring, three radios per high site and one at each of 20 SR extensions.** The resulting 32-radio region kept quiet sites useful under mixed demand. A temporary lane reservation helped at event venues. For sustained events a second radio at the busy SR site protected sensors and chat together. A ring only works if all four backbone links qualify in both directions.

## Which radios earn their place?

On the ring with 624 planned private turns/h, the 32-radio split plan delivered 626.5 ordinary messages/h from 630.4 offered in the scored cohorts. It verified 10,011/10,086 planned turns (99.26%), collected 98.45% of routine readings and delivered 3,071/3,072 critical alarms within three minutes. Only 26.33% of ordinary chat arrived within ten seconds. The four MR sites accounted for 58.70% of all successful trunk record endpoints, counting both ends of each hop. This is a modeled transit measure with a different denominator from the public relay data.

At light demand the 28-radio plan looked similar on ordinary receipts (99.22%), but delivered only 3,042/3,072 alarms on time. At 13,440 periodic samples/h with the same private demand, that plan collected 91.14% of routine readings. The 32-radio split plan reached 98.20%, with 78.36% fresh at three minutes. A second radio at every extension reached 98.21% collection. For sensor-heavy areas, equip the high sites first.

### Four towns simultaneously hosting events

These eight-seed rows share 88,734 planned private turns and 3,072 critical readings each. All use the same ring and the same 416 enrolled clients. Chat includes private turns delivered by close, with receipts counted separately. Group percentages here measure delivery to intended towers within 60 seconds. The last column measures periodic readings from the four towns only.

| Plan | Radios | Chat/h | Chat ≤10 s | Chat ≤60 s | Verified | Groups at towers ≤60 s | Alarms ≤180 s | Town samples collected |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Lean | 28 | 3,999 | 39.17% | 57.87% | 65.93% | 44.90% | 98.96% | 1.52% |
| Split | 32 | 5,471 | 35.89% | 57.34% | 97.11% | 61.93% | 99.93% | 5.94% |
| Reserved | 32 | 5,518 | 39.96% | 85.38% | 99.41% | 70.08% | 99.58% | 99.06% |
| Wide | 36 | 5,524 | 36.11% | 82.04% | 99.52% | 82.46% | 99.93% | 88.16% |
| Town | 36 | 5,522 | 39.19% | 86.32% | 99.50% | 82.22% | 99.93% | 99.00% |
| Fringe | 36 | 5,468 | 35.97% | 57.28% | 97.00% | 64.74% | 99.97% | 6.37% |
| Mixed | 40 | 5,520 | 37.18% | 85.33% | 99.45% | 85.51% | 99.93% | 99.16% |
| Dual | 52 | 5,521 | 35.47% | 81.86% | 99.46% | 84.45% | 100.00% | 90.90% |

The split plan's 76.82% network-wide periodic collection concealed a highly localized failure. Quiet extensions collected 97.64% while the towns' queues filled with messages, receipts and fan-out. The busiest queue peaked at 177 records. Reserving a feeder lane reduced that peak to 42. The town plan reduced it to 26, reached 98.32% region-wide periodic collection and delivered 99.63% of eventual multicast listener copies. Under that plan 3,070 alarms arrived on time. The reserved plan lost 13 alarms in total and gave other cells fewer timely group updates.

In the four-seed sensitivity that gave the extra feeder exactly the same erasure rate as SF7, the town plan still collected 99.11% of town samples. Moving those four extra radios to fringe cells yielded 7.13% with the same loss assumption. Even clean feeders and removal of the local placement penalties yielded only 10.59% under the unweighted split at this load. The busiest cells need enough turns.

### One town hosting an event

One busy SR site generated most of the 1,800 planned private turns/h. There were 28,338 scored turns per plan. A single additional board gave the best one-minute result in this comparison. The schedule-only change gave the best ten-second result. Receipt differences were small.

| Ring plan | Radios | Chat ≤10 s | Chat ≤60 s | Verified | All periodic samples collected | Peak queued records |
|---|---:|---:|---:|---:|---:|---:|
| Split | 32 | 40.35% | 84.87% | 99.56% | 97.81% | 45 |
| Reserve one lane at the affected high site | 32 | 43.63% | 85.53% | 99.39% | 98.50% | 17 |
| Add a radio at the event site | 33 | 42.06% | 86.47% | 99.50% | 98.42% | 15 |
| Add a radio at all four towns | 36 | 42.27% | 85.52% | 99.48% | 98.41% | 13 |

### Losing one backbone link

The table tracks first messages generated across districts during the same 15 minutes, with arrival required within 180 seconds. Field runs use split feeders. Four-event runs give the four towns second radios. The last column measures delivery of regional multicast to towers in other districts within 60 seconds of generation during the event outage, across 828 intended branches.

| Backbone | Physical links | Field, intact | Field, cut | Four events, intact | Four events, cut | Event multicast during cut |
|---|---:|---:|---:|---:|---:|---:|
| Star | 3 | 116/120 | 66/120 | 665/697 | 345/697 (49.50%) | 34.42% |
| Line | 3 | 115/120 | 58/120 | 678/697 | 407/697 (58.39%) | 45.89% |
| Ring | 4 | 116/120 | 115/120 | 680/697 | 671/697 (96.27%) | 73.31% |
| Full mesh | 6 | 116/120 | 116/120 | 682/697 | 677/697 (97.13%) | 83.57% |

All 120 field openers eventually arrived on each cut topology. A long closing window hides the service gap. The two three-link networks lost connectivity to one district. The ring kept a route between all four sites. Where six dependable paths exist, the fully connected option used the same number of radios and improved timely multicast in this particular outage. The test does not establish that a cut improves the mesh or that every possible cut has the same impact. The ring used four qualified paths and came within six timely event openers of the full mesh.

## What the public traffic data tells us

[Capital District Mesh](https://cdme.sh/repeaters) lists repeater relays in New York's Capital Region. In the [dashboard feed](https://cdme.sh/nodes.php) updated 2026-12-29 18:17:49 UTC, 372 of 381 listed rows had positive 24-hour counts. Median activity was 63 relays per listed row, with a maximum of 5,534. The top 19 rows contributed 81,548 of 161,620 counts (50.46%), the top 48 contributed 77.70% and the lowest 190 contributed 3.05%. The last-hour column showed similar concentration, with the top 20 contributing 4,293 of 8,019 (53.54%).

These are sums of the displayed per-repeater fields. The feed's separate summary reported 340 repeaters and 156,475 relays. Its population differs from the table and the cause is unresolved. No station identities or locations were retained. For a fresh snapshot, sum `r24` and `r1` separately across the `nodes` list, excluding names ending in 🚫 as in the dashboard, then rank each column in descending order. The live results will change.

Transit can dominate a good site. An observer may miss traffic at poorly visible sites. [MeshMapper explains](https://wiki.meshmapper.net/backbone/) how repeated observations, ambiguous paths and link attribution change a site's rank. The simulation uses concentrated demand as a sensitivity test. It does not convert a repeater count to a subscriber count, RF quality or successful conversations.

A second scale comes from [coastal British Columbia's Ridgeline report](https://ridgeline.meshbc.ca/faq) for 19 November 2026 UTC. Its 11,063 distinct packets produced 514,759 observations, including 2,159 distinct channel texts and 621 direct texts. Those two text counts correspond to roughly 90 and 26 packets/h. The `coastal` run offers 90 regional posts/h and 27 ordinary private turns/h, rounding to complete conversations. It retains periodic sensors and four weather broadcasts/h, with no synchronized priority incidents. This is a volume reference. Neither data source measures recipient delivery or defines a LoraCell protocol rule.

## Sites, radios and routes

Four well-placed MR towers each serve 48 clients and five nearby SR cells. Each district has one town with 24 clients and four quiet sites with eight clients each. The 24 cells serve 416 clients and generate 8,320 periodic readings/h. In the sensor-heavy run, each quiet site serves 24 clients for a total of 672 and 13,440 readings/h. The site counts and traffic mix are choices for the experiment.

Each site is PPS-backed. All client traffic goes through its serving tower. Each SR has a single parent and carries no transit for third-party cells. A high site uses one MR access radio that also handles a shared SF7 feeder lane, optional parallel feeder radios, and a dedicated SF9 backbone radio. Co-located boards use the existing short-range Wi-Fi model. No inter-site internet, BLE or timing relay is available.

| Plan | Radios at each high site | SR sites with a second radio | Total | Feeder assignment |
|---|---:|---:|---:|---|
| lean | 2 | 0 | 28 | One rotating SF7 lane |
| split | 3 | 0 | 32 | Two rotating SF7 lanes |
| reserved | 3 | 0 | 32 | One lane for each district's town, the other rotates among four quiet sites |
| focus | 3 | 0 | 32 | Reserve a lane only in the district hosting the event |
| one | 3 | 1 | 33 | Split plus an extra SF9 feeder to the one event site |
| wide | 4 | 0 | 36 | Three rotating SF7 lanes |
| town | 3 | 4 | 36 | Split plus an extra SF9 feeder to each town |
| fringe | 3 | 4 | 36 | Split plus an extra SF9 feeder to the weakest site in each district |
| mixed | 3 | 8 | 40 | Towns and weakest sites share the extra SF9 turns |
| dual | 3 | 20 | 52 | All SR sites rotate through the extra SF9 turns |

Each SF7 lane provides two turns per direction per ten-second beat. Each district with dual-radio extensions has two extra SF9 turns per direction on the second feeder board, staggered around its SF7 turns. Upgrading every extension divides those extra turns among five sites. A second board provides another scheduled opportunity on the same route. It does not provide another parent or cure a client's local RF loss.

The four high sites form a star, line, ring or fully connected network. Six duplex SF9 rounds per ten-second beat rotate through sets of disjoint edges. The star center can use one edge per round. The ring and fully connected layouts can use two disjoint edges per round. That spatial reuse depends on isolation. Routing uses deterministic shortest paths and splits group traffic only at a branch. A 15-minute outage disables link 0–1 in both directions, starting halfway through the first scored hour. The routing table changes 30 seconds after failure and restoration. In-flight queues keep their original next hop. Isolated destinations retain their ordinary bounded queues. This assumes known backup routes and a common failure notice, with no new signaling charge. The test covers a single broken backbone link. A failed parent would isolate its five SR cells.

## Workload and RF assumptions

| Load | High site turns/h each | Town turns/h each | Quiet site turns/h each | Planned ordinary total/h |
|---|---:|---:|---:|---:|
| field | 120 | 24 | 3 | 624 |
| sensors | 120 | 24 | 3 | 624 |
| busy | 144 | 240 | 12 | 1,728 |
| solo | 120 | One at 1,200, three at 24 | 3 | 1,800 |
| event | 144 | 1,200 | 12 | 5,568 |

The four high sites account for 77% of planned private turns in the field scenario. Private conversations alternate six short messages, with replies gated by decode. Local shares target 35%, 65% and 25% for the three classes before rounding to whole conversations. The single venue uses 80% local. A receipt counts only when it reaches the original sender. The denominator includes blocked replies. The cohort closes an hour after the opener. Random opener times make the measured hourly offer differ slightly from its target.

Except for the coastal reference, each hour adds 30 regional posts, 12 posts per district, four weather broadcasts and eight synchronized incidents. An incident adds one critical sensor report and one urgent private message per cell. The [neighbor experiment](loracell-neighbor.md) supplies the shared SF10 pool, conditional signed timing recovery and immediate forwarding by one paired listener. Critical reports must reach the original tower and district collector within 180 seconds. Routine readings have no receipt. Collection counts arrival by simulation end, with freshness reported separately at 180 seconds. Multicast uses trunk custody and counts each intended listener once.

* The original balanced client geometry is retained within each class. Quiet SR sites receive an extra 2, 3, 4 or 5 dB of local obstruction after initial balancing, one of each per district. The neighbor path also pays the obstruction at the listening site. High sites and towns have no added gain.
* Backbone packet erasure is 3%. The five feeder rows from town to outermost site use 10%, 15%, 20%, 25% and 35% at SF7. Optional SF9 turns use 5%, 6%, 7%, 8% and 10%. The last two rows lose both feeder profiles for a site-offset minute every half hour. The `equal` sensitivity removes the assumed SF9 loss advantage while retaining extra turns. The `access` control keeps local obstruction with clean 5% feeders. The `clear` control also removes that added obstruction.
* These are scenario assumptions. The relay data does not establish a propagation model. The simulation preserves per-radio half-duplex timing, packet airtime, 30 ms data guards, keyed fixture positions for client traffic, bounded queues, retry and status traffic. Backhaul uses distinct logical transmit positions. Each transmission is under 400 ms. Aggregate geographic dwell, co-site blocking, inter-cell interference, antenna isolation, secure enrollment and timing acquisition require separate qualification.

## Reproduction and limits

The [simulator](../tools/loracell_tiers.py) runs 70 configurations across 444 four-hour trials, with 888 scored regional hours. The outer hours allow queues to warm up and drain. Use the same seeds for paired comparisons. The main field, single-event, four-event and link-cut comparisons use eight seeds. The coastal, busy, sensor-heavy and alternate RF cases use four. The 204 planned turns scored in the coastal split case all had receipts. That small cohort cannot establish near-perfect performance. In that same run 86.36% of group branches reached the destination tower within a minute, with 99.62% of intended listener copies arriving by expiry.

The CSV separates offered private turns, actual submissions, arrival and verified receipt. An opener created during the 15-minute test interval contributes to `cut_requests` only if it crosses districts. `cut180` counts arrivals within three minutes of generation. `cut_done` uses the ordinary one-hour close. `cut_groups60` counts regional branches into other districts within one minute of generation. The same interval is scored in runs with the link intact. The `row1` sample fields cover the four towns, with rows 2 through 5 corresponding to the four increasingly obstructed groups. Per-class chat is attributed to the sender. Radio airtime, drops, retries, maximum queue and peak site TX cover the whole run. Class-specific TX seconds per site per hour use the scored hours.

The [tests](../tools/test_qk_tiers.py) check route connectivity and loop freedom, radio conflicts over 90 beats, matched traffic, sample accounting and actual receipts. Reproduce from the repository root with Python 3 and a fresh cache.

```sh
runs=$(mktemp -d)
python3 -B tools/loracell_tiers.py --study --workers 6 --cache "$runs" > /tmp/loracell-tiers.csv
python3 -B tools/loracell_tiers.py --study --per-seed --cache "$runs" > /tmp/loracell-tiers-seeds.csv
python3 -B tools/loracell_tiers.py --graph ring --plan one --load solo --seeds 1710
python3 -B tools/loracell_tiers.py --graph ring --plan town --load event --cut --seeds 1710
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
shasum -a 256 -c docs/qk-cell-v1.sha256
```

This experiment builds on the [regional simulator](loracell-regional-baseline.md) separately from [frozen v1](qk-cell-v1.md). The results describe these offered loads and schedules. They do not measure saturation, field coverage or performance against MeshCore.
