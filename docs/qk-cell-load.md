# QK tower occupancy and chat capacity

Offline simulation · Jonathan Yantis · MIT · Generated data CC BY 4.0

**Plan for 96 SR, 48 MR or 24 LR resident clients per tower.** Allow another eighth of the layout for visitors when traffic permits. Keep the final eighth available for handoffs and recovery. These are proposed admission limits for the [90/180 second standby policy](qk-standby.md). They leave room for a changing mix of clients. The model tests stationary populations and does not establish a handoff success rate.

| Cell and modeled radius | Residents | Total with visitors | Handoff reserve | Layout maximum | Private offers/h to plan for |
|---|---:|---:|---:|---:|---:|
| SR, building or venue, 60 m | 96 | 112 | 16 | 128 | 1,152 |
| MR, IP core, 2.5 km | 48 | 56 | 8 | 64 | 96 |
| LR, coverage and relay, 12 km | 24 | 28 | 4 | 32 | 36 |

Count each client with current cell service once, including sleeping clients and listeners. A retained credential alone consumes no seat. Give visitors temporary service only with fresh authenticated admission. Let a quiet client's 40-second chat lease expire while retaining its admission and sensor schedule. At the ordinary limit, defer new service or direct applicants to another suitable cell. Preserve established clients. Release an old assignment only on confirmed transfer or lease expiry.

The [implementation study](qk-simplify.md) tests a smaller tower scheduler, bounded client history and shared-slot feedback against these workloads.

## What the resident plan delivers

The region has six SR, twelve MR and six LR towers serving **1,296 clients**. The budget assumes 12, 2 and 1.5 private posts per resident-hour respectively, averaged over all residents. Every client also produces 20 readings/h. Group chat and weather continue throughout. These are traffic assumptions, not equal per-client quotas.

| Per origin tower | Private deliveries/h | By 10 s | By 60 s | Delivered by 1 h | Median / p95 seconds | Core readings/h |
|---|---:|---:|---:|---:|---:|---:|
| SR | 1,150.5 | 54.53% | 94.47% | 110,435 / 110,669 (99.79%) | 8 / 62 | 1,910 |
| MR | 94.6 | 31.45% | 82.72% | 18,154 / 18,277 (99.33%) | 17 / 141 | 947 |
| LR | 34.2 | 20.67% | 78.09% | 3,279 / 3,323 (98.68%) | 24 / 264 | 454 |

Together the towers delivered **8,243.5 private messages and 25,549.6 readings per busy hour**. Multicast produced 59,257 first listener receptions/h, counting each subscriber separately. Over the complete four-hour runs, 98.24% of readings reached a core and 99.36% of intended regional listener receptions succeeded. No relay queue drops were recorded. No private offers overflowed a client queue in the scored resident cohort. Weak-recipient delivery by expiry was 98.90%, 97.11% and 95.95% respectively.

A relay sees more work than its own subscribers originate. An LR tower averaged 65 successful private messages/h involving one or both local endpoints and transmitted another 229 distinct private IDs/h on behalf of other sites. MR averaged 142 and 69 respectively, including the six standalone cores. Count a forwarded ID only once per forwarding site in the interval, even after retries. These transmissions do not establish final delivery and cannot be added to regional goodput.

## Deciding when to pause admission

Use two independent checks, available seats and traffic pressure. The hourly targets above are a planning guide for a particular mix. Use actual downlink occupancy to account for inbound messages, group copies and retries. Also watch the age and depth of client queues, failed access attempts and relay backlog. A tower cannot see every unsuccessful sender.

| Resident plan | Occupied downlinks | p95 over five minutes | Mean site LoRa TX, s/h | Peak rolling site TX, s | Downlink warning active |
|---|---:|---:|---:|---:|---:|
| SR | 61.0% | 74.6% | 225 | 244 | 2.2% |
| MR | 55.5% | 81.1% | 169 | 225 | 7.6% |
| LR | 51.3% | 73.3% | 390 | 430 | 2.5% |

- Count used data downlink positions over nonoverlapping five-minute windows. The layout provides 2,120 per hour at SR after management substitutions, and 1,080 each at MR and LR including the protected downlink. A single packet can carry two SR messages. SR has three waves of six express upload slots per beat. MR and LR have two and one express slots respectively, in addition to primary and recovery service.
- Pause new discretionary leases and visitor admissions after two consecutive windows at or above 75% occupancy, or one at or above 90%. Reopen after two consecutive windows below 60% if queues are healthy. Keep the handoff reserve separate. The warning column replays this rule on the original traces starting open at each site. It measures the fraction of five-minute boundaries in the paused state. No offered traffic was removed.
- Preserve chat priority and backhaul custody. As an additional safeguard, a client reaching half its 16-message queue could flag congestion, defer further nonurgent submissions locally and use shared recovery after failed attempts. Avoid extra polling while blocked. This proposed safeguard was not simulated. Do not infer spare upload capacity from a clear downlink warning.
- The site TX total combines the local LoRa radios and excludes clients, BLE and the QK carrier. The model uses a separate 1,800 s/h site budget, checks 361 beats conservatively and retains the 400 ms burst bound. Spare TX seconds cannot replace a missing uplink, paging appointment or relay turn. These are simulation settings, not regulatory findings.

## How much margin is useful?

Each row lists SR / MR / LR. All cells change load together. The first four cases scale private demand with enrollment. The last three hold the resident count at 75% and vary private traffic.

| Scenario | Private offers per tower-hour | By 60 s, % | Downlink warning active, % | Private queue overflows |
|---|---|---|---|---|
| 50% | 768 / 64 / 24 | 96.4 / 87.3 / 80.6 | 0 / 2.2 / 0.8 | 0 / 0 / 0 |
| 75% | 1,152 / 96 / 36 | 94.5 / 82.7 / 78.1 | 2.2 / 7.6 / 2.5 | 0 / 0 / 0 |
| 87.5% | 1,344 / 112 / 42 | 93.2 / 79.1 / 78.1 | 27.2 / 16.5 / 1.6 | 0 / 0 / 0 |
| 100% | 1,536 / 128 / 48 | 91.2 / 76.2 / 76.0 | 73.4 / 24.5 / 4.4 | 1 / 0 / 0 |
| 25% extra traffic | 1,440 / 120 / 45 | 91.4 / 77.6 / 74.9 | 52.6 / 19.5 / 3.2 | 0 / 0 / 0 |
| 50% extra traffic | 1,728 / 144 / 54 | 86.1 / 74.6 / 71.4 | 89.7 / 33.9 / 8.5 | 6 / 0 / 0 |
| Six posts per resident-hour | 576 / 288 / 144 | 96.5 / 43.7 / 42.4 | 0 / 89.2 / 59.7 | 0 / 11 / 9 |

Holding total private demand at 1,152 / 96 / 36 while increasing enrollment from 50% to 100% moved mean downlink occupancy from 60.0 / 54.4 / 49.5% to 61.3 / 56.0 / 51.8%. With private traffic turned off at 75%, group service still filled 17.6 / 42.4 / 45.9%. Quiet sensors are relatively cheap under this layout. The resident reserve is a policy choice to accommodate arrivals and bursts. The sweep found no sharp failure threshold at 75%.

### Concentrated senders

At 75% enrollment, changing which clients could participate in private exchanges exposed an LR bottleneck. All admitted devices still reported readings. These are randomly chosen pools, so RF conditions also vary with the selected peers.

| LR private pool | Target/h | Delivered by 1 h | p95 seconds | Overflowed offers | Downlinks filled |
|---|---:|---:|---:|---:|---:|
| 24 | 36 | 3,279 / 3,323 (98.68%) | 264 | 0 | 51.3% |
| 6 | 36 | 3,266 / 3,366 (97.03%) | 383 | 5 | 51.2% |
| 3 | 36 | 3,255 / 3,401 (95.71%) | 534 | 31 | 51.5% |
| 3 | 24 | 2,196 / 2,257 (97.30%) | 463 | 7 | 49.3% |

The smaller pools use 96 / 16 / 6 or 96 / 8 / 3 possible participants across SR / MR / LR. The final row also reduces MR demand to 72/h. Delivery depends on who can upload and receive. Even the reduced LR load had overflows with no downlink warning. Prefer SR for a dense conversation when the link is usable.

## Full enrollment under heavier traffic

A separate [tower load sweep](../tools/qk_cell_load.py) kept all 1,728 seats occupied. Rates below count successful first private receptions attributed to the sender's tower. Higher throughput came with longer queues. In the last row, median latency reached 308 / 210 / 300 seconds.

| Offered/h, SR / MR / LR | Delivered/h | By 60 s, % | By expiry, % | Populations |
|---|---|---|---|---:|
| 1,500 / 100 / 40 | 1,493 / 99 / 41 | 91.6 / 79.9 / 75.6 | 99.76 / 99.15 / 98.59 | 8 |
| 2,100 / 300 / 160 | 2,086 / 299 / 158 | 75.7 / 34.7 / 30.0 | 99.72 / 98.72 / 95.82 | 4 |
| 3,000 / 540 / 360 | 2,563 / 480 / 308 | 17.3 / 11.1 / 6.8 | 88.18 / 90.72 / 86.77 | 2 |

At 1,500 / 100 / 40, four SR offers overflowed out of 143,652. LR forwarded another 291 distinct private IDs/h over LoRa. The high-load runs explore congestion. They give no service guarantee or maximum capacity.

## Method and reproduction

The [occupancy simulator](../tools/qk_occupancy.py) selects nested random subsets after [RF placement and balancing](../tools/qk_coverage.py). The same primary positions remain in the frame. Unoccupied seats generate no readings. The multicast publication schedule stays in place. If an original publisher is absent, an enrolled subscriber takes its place, preferably in the same cell. The radii define synthetic catchments with a prescribed link margin at the edge. They are not field measurements.

Six standalone IP hubs and six MR–LR–SR branches use 36 LoRa radios, independent PPS at every tower, 100 ms IP transit and an 8,000 B/s BLE interlink per two-radio extension. The [focused layout](qk-slots.md) uses 30 ms data guards, a full signed schedule every 60 seconds, four relay ACK opportunities and 5% backhaul loss. Weak clients miss six consecutive grants together every half-hour in addition to ordinary losses. No added link gain is assumed. Standby checks occur every 30 seconds and active checks every 10 seconds. Live group subscribers keep listening. This study excludes optional endpoint receipts. Delivery records a first decode.

- Six alternating posts form an exchange, including replies after loss. Starts are uniform across four hours with wraparound. Reply gaps are sampled from 5, 10, 15, 20, 30, 45, 60 and 90 seconds. The model rounds demand to complete exchanges. Approximately 90%, 50% and 10% of private traffic stays local to SR, MR and LR respectively. Remote demand pairs endpoints across sites. The local-only and scattered-message controls vary routing and conversation reuse.
- Simulate from 17:00 to 21:00. Count completions from 18:00 to 20:00, including arrivals from the first hour. Score latency and loss for posts born in those middle hours followed to their one-hour expiry under continued demand. This explains why an hourly result can exceed the nominal target. Deadline fractions include missing offers. Latency percentiles include successful receptions only. Private overflow counts use the same offer cohort. Network sensor, listener and relay loss metrics cover all four hours, including unfinished work at cutoff.
- Eight seeds give 96 SR, 192 MR and 96 LR busy site-hours per occupancy case. The 120 occupancy runs include the same eight resident baselines under both `scaled` and `fixed`. Count them once. The load sweep adds 92 runs. Results pool correlated observations and do not predict a particular site's performance. No live roaming, admission feedback, extra hardware capacity or precision qualification is inferred.

Run from the repository root. Each invocation writes CSV to standard output. Add `--save DIRECTORY` to retain fresh trials or `--read DIRECTORY` to replay the same configuration.

```bash
seeds=(1710 1711 83171 83172 1953 2492 3781 9440)
python3 -B tools/qk_occupancy.py --cases scaled fixed --eighths 4 6 7 8 --seeds "${seeds[@]}"
python3 -B tools/qk_occupancy.py --cases quiet plus25 plus50 six talkers spread paced --eighths 6 --seeds "${seeds[@]}"
python3 -B tools/qk_cell_load.py --rates 1500,100,40 1800,90,20 --seeds "${seeds[@]}"
python3 -B tools/qk_cell_load.py --rates 300,20,20 600,60,40 800,400,160 900,100,60 1200,100,40 1200,140,80 1500,100,60 1500,180,100 1800,240,120 2100,300,160 2400,420,240
python3 -B tools/qk_cell_load.py --rates 2700,480,300 3000,540,360 --seeds 1710 1711
python3 -B tools/qk_cell_load.py --pattern local --rates 800,400,160 900,100,60 1500,180,100 2100,300,160
python3 -B tools/qk_cell_load.py --pattern scatter --rates 900,100,60 1500,100,40
python3 -B tools/qk_cell_load.py --burst 0 --rates 1500,100,40
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
```
