# SR, MR and LR cells on an IP core

Offline simulation · Jonathan Yantis · MIT

**Keep building traffic local. Give long-haul links explicit time to move sensor batches.** The 24-cell study uses 12 MR towers with IP. Six serve their own area. The other six also serve a branch with an LR extension and an SR venue beyond it. Each non-IP site pairs a parent-facing LoRa transceiver with the local tower over BLE within 2 m. That gives 36 LoRa radios and 1,728 active seats. Every tower requires local qualified PPS. BLE carries data only.

[Changing traffic and regional chat repair](qk-adaptive.md) · [Simulator](../tools/qk_profiles.py) · [Sweep driver](../tools/qk_profile_runs.py) · [Routing and dwell assumptions](qk-regions.md) · [Earlier sensor trial scope](qk-v1.md)

## Hourly throughput

The main runs use two 24-hour trials, seeds 1710 and 1711, no drain. Each row below includes weather and group chat with up to two broadcasts per receiving cell. All three runs disable individual endpoint receipts. Report unique 16 B readings at the core and private messages at the destination. Count by originating cell even when a message uses multiple hops. Each multicast publication has multiple intended listeners. A repeated reception contributes no new application data.

| 24-cell workload | Readings at core/h | Private messages delivered/h | Distinct listener deliveries/h | Readings + private payload B/h |
|---|---:|---:|---:|---:|
| Sensor, three-minute reporting | 34,486 | 0 | 24,186 | 551,776 |
| Balanced, 15-minute reporting and half private load | 6,780 | 5,256 | 24,165 | 192,575 |
| Private messages, full load | 0 | 10,509 | 24,132 | 168,144 |

About 160 original group publications per hour were offered in each case. Listener counts include one delivery per unique publication and listener. These are separate workloads. Do not sum their peaks or count each RF copy as a new message.

| Profile | Role | Cells × seats | Access / page SF | Local private share | Core readings per cell-hour, sensor run | Private deliveries per cell-hour, message run |
|---|---|---:|---|---:|---:|---:|
| SR | Building or event | 6 × 128 | 5 / 7 | 90% | 2,551.6 | 794.4 |
| MR | IP core and local service | 12 × 64 | 7 / 8 | 50% | 1,279.0 | 398.7 |
| LR | Distant site and relay | 6 × 32 | 9 / 9 | 10% | 638.1 | 159.8 |

The private run offers 800, 400 and 160 messages/hour per SR, MR and LR cell respectively. Remote destinations are weighted by other cells’ configured nonlocal demand. Of 10,509 delivered per hour (99.42%), 6,768 stayed within a cell and 3,741 crossed a boundary. The mean was 438 per cell-hour. In the mixed case **5,256 private deliveries plus 6,780 core readings** give about 12,036 unique payloads/hour, averaging 501.5 per cell, before group traffic. Private delivery was 99.54% and core collection 98.09%. Private uploads and queue completions take precedence over readings on shared client lanes.

The [previous 24-cell corridor](qk-regions.md) delivered 5,732 messages/hour, 239 per cell, from 240 offers per cell with every message routed and requesting proof. That workload did not measure maximum repeater capacity. The new mix changes locality, payload demand, receipt policy, PHY and the number of IP hubs.

## Choosing the frame

A three-minute epoch has 16 data rows of 7.6 s. Serialize the three access phases in each branch, then the two RF links. A row reserves 8 uplinks for SR, 8 for MR and 4 for LR. Each SR client has one opportunity per epoch. MR and LR clients get two. Reserve two fallback slots per row at SF7, SF9 and SF10 respectively, held idle in the study. Access slots are 110, 140 and 240 ms. Each 88 B maximum uplink fits with at least 90 ms guard. The signed page includes the receipt map, parked map and selectors. SR needs nine bits per selector for 128 seats and two mode bits.

| Frame | SR / MR / LR downlinks per epoch | MR–LR SF9 and LR–SR SF7 service per eligible row | Longest row |
|---|---|---|---:|
| Balanced | 80 / 64 / 32 | One parcel each way per link | 7.307728 s |
| Sensor | 32 / 48 / 32 | Two toward IP, one away per link | 7.446592 s |

Allow 216 B per trunk packet including 24 B of link protection. Each scheduled transfer has one second of local BLE staging per direction involved, with 32 B local overhead and 400 B/s assumed net. Stage both upstream transfers before their RF turns. The bridge accepts custody and retries a failed parcel in a later epoch. Advance only on the following row or later. Cumulative controls are charged every epoch. Control delivery and durable storage are assumed when a link is available. Neither an IP service interruption nor a lost control ACK is modeled independently.

The [400 ms per-frequency constraint](qk-regions.md#dwell-and-rf-accounting) covers access, QK, control and trunk TX. The longest possible transmission is a five-record LR grant at 356.608 ms. A second upstream link position uses a distinct scheduled hop. The site TX ceiling remains 1,800 s per rolling hour, including both LoRa radios at an extension, with QK accounted separately. For the dense sensor case the LR mean was 155.30 s/h and the highest site rolling charge was 171.90 s. Client uplinks and BLE are outside that site account.

## Sensors and scale

Routine sensing requests **no endpoint receipt**. In the moderate-load cases the signed uplink bitmap allows up to two later retries before a newer reading replaces the old one. Use `--sensor-retries 0` to suppress those retries. In the dense test every client sends the most recent four readings together each epoch, without using feedback to choose readings. A full packet is 24 B plus four 16 B values. The serving tower deduplicates before export. The four-value window assumes implicit per-sample sequence offsets and a fixed reporting interval.

For the 24-cell, three-minute test the towers collected 1,657,458 of 1,658,880 readings. The core received **1,655,328 (99.786%)**. A second seed pair (83171 and 83172) gave 99.792%. Samples can arrive late. Successful P95 was two epoch steps, about six minutes on this grid. Only 37.97% reached IP before the very next sample. A remote sample first gets a trunk turn in the following epoch. Use a different schedule for real-time alarms.

| Cells | Sensors | Core readings/h at 15-minute cadence | Delivery to core |
|---:|---:|---:|---:|
| 4 | 288 | 1,149 | 99.73% |
| 12 | 864 | 3,447 | 99.73% |
| 24 | 1,728 | 6,894 | 99.74% |
| 48 | 3,456 | 13,788 | 99.74% |

The size sweep uses one local multicast broadcast, normal gateway service and staggered reports. The additional 48-cell three-minute sensor check used two broadcasts, four-value history and one 24-hour trial. It returned 68,974 readings/hour (99.79%). These scale results assume independent access coverage areas and adequate spatial reuse across LR trunks.

- With three-value history and a 128-record bridge queue, the sensor frame delivered 96.88% to the core. Increasing each directed queue to 256 records with eight reserved for multicast raised delivery to 99.51%. Four-value history raised that to 99.79%. Provision RAM for records, indexing, retry state and durable storage before choosing these limits.
- Holding three-value history and the larger queues constant, sharing long-link turns between two branches reduced collection to 85.81%. Direct IP at LR or SR yielded 99.54% or 99.61% with unshared links. Try `--edge direct` only where an SR head really reaches MR. The options `lr-ip` and `sr-ip` give those cells their own IP path.
- The high-rate result requires trusted aggregation into 24 B records. Opaque 48 B records halve records per trunk packet. In the smaller-queue three-value test this change reduced collection from 96.88% to 86.26%. Exporting a subset or adding IP can reduce bridge load. Always keep private peer messages sealed to their endpoint.

## Multicast without receipt traffic from listeners

The weather publisher at an IP hub offers four updates/hour to half the seats in each cell. Regional group chat offers 12 posts/hour total to a quarter of seats. Each venue branch offers 24 posts/hour to half its MR, LR and SR seats. Chat posts start on client uplinks. The sender does not count as its own listener. These are static subscriptions. Membership changes and rekeying are outside the model.

Route one copy per shared edge, split at branch points, and stop retrying after durable custody or expiry. Use the existing link controls. At each participating tower, send once and optionally send a second time in a later epoch using a different center. Reserve a different local slot if the first center comes up again. Keep one stable application identity through retries, use fresh link protection on each TX and suppress duplicate application deliveries. No subscriber sends an ACK. Age out weather at the next update and chat after 20 epochs. Serve first copies before repeats, earliest expiry first within each class.

| 24 cells, 15-minute readings, 12 group slots per epoch | Weather audience | Regional chat audience | Event chat audience |
|---|---:|---:|---:|
| One broadcast | 87.88% | 86.57% | 87.13% |
| Two, three minutes apart | 98.41% | 97.57% | 97.91% |
| Second only at SR and LR | 93.40% | 92.76% | 94.88% |
| Two, 50% persistence per epoch, three-minute gap | 92.92% | 92.06% | 92.49% |
| Two, 50% persistence per epoch, six-minute gap | 95.31% | 94.83% | 95.28% |
| Two, 90% persistence per epoch, three-minute gap | 88.48% | 87.67% | 88.10% |

One extra broadcast increased mean group TX from 1.79 to 3.57 s per site-hour with unchanged backhaul transfers. In both cases 39,304 of 39,411 intended cell transfers after source custody completed by cutoff. All 37,986 transfers with a full lifetime available finished in these trials. Of 1,184,981 intended listener deliveries in the two-copy case, 1,160,164 succeeded. Counts include source failures in the audience denominator. The persistence stress model blocks an otherwise successful recovery with probability `p` raised to the number of elapsed epochs. It represents residual blockage after a miss. Persistent dead spots require RF changes.

An important difference is the local broadcast queue. At 60 regional and 60 event posts/hour, four broadcast slots per epoch with one copy reached only 60.07% of regional listeners even though 99.87% of admitted copies reached the destination cell. With 12 slots and two attempts, 97.24% of regional listeners were served. First copies should displace repeats whenever queues fill.

## One busy pair

At 240 private offers/hour combined for two SR clients with no other traffic and no endpoint receipts, the ordinary allocation delivered 34/hour. Eleven extra uplink opportunities per endpoint with a four-job source queue reached 143/hour. With 32 queued jobs allowed it reached 238/hour (99.42%). The simulator batches arrivals by epoch, so a four-job queue can discard a burst before the first slot. The extra positions fit in the balanced row and use otherwise spare RF time. These are preassigned positions. Dynamic negotiation is unmodeled. The successful P95 remained nine minutes. This is a throughput experiment, unsuitable as a claim of conversational latency.

## Reproduction and limits

Run from the repository root with Python 3.9+. Add `--json` for layout, packet counts, missing endpoints and per-role metrics. The following commands cover the high sensor, mixed and multicast runs.

```sh
python3 -B tools/qk_profiles.py --groups --load 0 --receipts 0 --sensors 1 --frame sensor --period 1 --history 4 --bridge-depth 256 --group-reserve 8 --broadcasts 2 --group-slots 12
python3 -B tools/qk_profiles.py --groups --load .5 --receipts 0 --sensors 1 --period 5 --broadcasts 2 --group-slots 12
python3 -B tools/qk_profile_runs.py fades
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
```

Set `--areas MR,MR-LR-SR --copies 6` for the default 24 cells. The sweep driver also accepts `sensors`, `groups`, `messages`, `mixed`, `pair`, `queue`, `fast`, `repeat` and `capacity`. Use `--hours 2 --trials 1` for smoke tests only. The main private-message example uses the mixed command without `--load .5 --sensors 1 --period 5`. Rates are per hour and the sample period and repeat gap are in 180 s epochs.

Assume 5% page, 10% uplink, 6% downlink and 5% trunk packet loss plus a 2% common multicast fade. These are synthetic inputs. SR, MR and LR are access profiles, not measured distances. Each cell still requires adequate timing and signed control reception. An SF9 access link alone does not extend SF7 QK coverage. Measure control margin, SF5 compatibility, co-site isolation, BLE service under load, actual channel occupancy and cross-area interference before relying on these estimates. No targets or hardware were operated. Original simulation outputs and derived data are CC BY 4.0, Jonathan Yantis.
