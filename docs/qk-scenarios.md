# QK frame simulator and first trial decision

Offline experiments · Jonathan Yantis · MIT

**Choose the sensor frame for the first trial. Give 16 quiet clients eight rotating turns every three minutes.** Keep their authorization and release idle primary allocations. If all 64 need quiet service, use at least 16 turns, or 32 for faster recovery. Use the message frame when downlink queues grow and continuous multicast is expendable. These are experiment settings. The [v1 hardware and RF limits](qk-v1.md) still apply.

## Run a comparison

From the repository root use Python 3.9+ with the standard library. The [scenario runner](../tools/qk_scenarios.py) first compares nine combinations in about a second on the study host. All frames see the same clients and arrival events for a given workload and seed.

```sh
python3 -B tools/qk_scenarios.py
python3 -B tools/qk_scenarios.py --workload sensor --sensors 320 --messages 1.85
python3 -B tools/qk_scenarios.py --workload message --messages 60 --receipts .15 --group-period 6
python3 -B tools/qk_scenarios.py --workload wake --plan sensor --polls 16 --policy rotate
python3 -B tools/qk_scenarios.py --workload wake --plan sensor --polls 16 --policy random
python3 -B tools/qk_scenarios.py --plan balanced --quiet 32 --quiet-share .2 --loss .3 --page-loss .15
python3 -B tools/qk_scenarios.py --help
```

**Read the output** from left to right. Sens% and Park% mean sensor custody and parked uplink custody, respectively. ULp95m measures minutes to successful uplink custody on an epoch grid. Msg% means receipt of data at the destination. Proof% and ACKp95m refer to client evidence reaching the sender for requested transactions. Feed% includes readings recovered one update later. DLms is mean optional tower charge per epoch. Free_ms is primary receive time released after paying for the parked slots, relative to that frame with every client fully booked and no parked pool. A negative value means the reserved pool costs more than it frees. Msg/h counts delivered private messages per tower-hour. Cell_s/h measures mean tower cell charge per hour including pages. Budget_s is the independent rolling ceiling, or preset for the per-epoch settings. A dash means no denominator.

Use `--json` for exact counts and limits. Absent counter keys mean zero. All open, expired, overflowed and undelivered work stays in the offered denominator. Latency percentiles condition on success and exclude sub-epoch alignment. A zero-epoch delay can still require most of three minutes.

| Adjust | Options |
|---|---|
| Cell TX only | `--cell-budget-s 3,4,5,6,8`, `--reserve-ms 0`, `--allocation rolling` or `even` |
| Offered load per tower per hour | `--sensors`, `--messages`, `--grants`, `--burst` for simultaneous one-off reports at mid-run |
| Receipt and group service | `--receipts 0.1`, `--best-effort` to disable even link retries for non-requested messages, `--group-period 0/3/6/12` in epochs |
| Allocation | `--quiet` out of 64, `--quiet-share` of aggregate arrivals, `--park-cap 16/32/64`, `--polls 4/8/16/32/64` |
| Shared slots | `--policy rotate`, `hybrid` or `random`. Hybrid devotes half the slots to first-attempt contention. |
| Stress | `--loss`, `--page-loss`, `--down-ms`, `--depth`, `--hours`, `--trials`, `--seed` |

Use a new entry in `FRAMES` to change the four integer allocations, number of quiet turns, access method, optional transmitter budget and group cadence. Add arrival mixes to `LOADS`. The runner checks row length. Set a separate [tower cell airtime budget](qk-airtime.md) to enforce rolling service limits. Changing PHY, frame length, batch size or number of downlink positions also requires revisiting the detailed timing and airtime calculations. None of these rows is authorized for transmission.

## Compare frame designs

One cell has 64 participants. All layouts retain the 180 s grid, 16 data rows, independent tower PPS, shared fallback space, keyed frequency schedules and encrypted link format. The first three cohorts each have 16 clients at SF7 for initial testing. The fourth combines eight SF8 and eight SF9 clients. New frame generations need signed activation and fenced grants. A workload does not choose a frame automatically.

| Frame | Primaries per client by cohort | Primary lanes | Quiet turns | Page B | Optional TX / epoch | Three feeds, each | Cell charge bound |
|---|---|---:|---:|---:|---:|---|---:|
| Sensor | 4/2/2/1 | 144 | 8 | 122 | 240 ms | 9 min | 7.511 s |
| Balanced | 2/1/1/1 | 80 | 16 | 114 | 260 ms | 18 min | 7.802 s |
| Message | 1/1/1/1 | 64 | 32 | 112 | 300 ms | Off | 8.642 s |

The first two preserve three [subscription streams](qk-delivery.md#three-subscription-groups) and the third trades them for private traffic. Bounds here sum 21 full control groups under the original 10 ms packet reserve. They exclude carrier timing. The 240/260/300 ms choices are study variables. All include multicast page expansion. None adds another timing packet. Five downlink positions remain the ceiling even with spare time.

| Workload | Sensors/hour | Messages/hour | Quiet clients | Share of arrivals from quiet clients |
|---|---:|---:|---:|---:|
| Sensor | 320 | 5 | 16 | 4% |
| Balanced | 160 | 15 | 32 | 15% |
| Message | 40 | 40 | 48 | 40% |

The basic matrix uses seed 1710, two towers, 12 trials of 24 hours each, 10% requested destination receipts, two grant records/hour per tower, 10% uplink loss and 5% receipt-page loss. Each cell has independently generated traffic. Two directions give 576 tower-hours per case.

| Workload | Frame | Sensor custody | Client delivery | Verified / requested | P95 proof | Recovered feed samples |
|---|---|---:|---:|---:|---:|---:|
| Sensor | **Sensor** | 99.91% | 99.51% | 288 / 292 | 18 min | 98.38% |
| Sensor | Balanced | 99.80% | 99.10% | 288 / 292 | 21 min | 98.27% |
| Sensor | Message | 99.75% | 99.10% | 284 / 292 | 21 min | Off |
| Balanced | Sensor | 99.49% | 98.50% | 748 / 769 | 21 min | 98.38% |
| Balanced | **Balanced** | 99.89% | 99.40% | 758 / 769 | 21 min | 98.26% |
| Balanced | Message | 99.91% | 99.52% | 760 / 769 | 18 min | Off |
| Message | Sensor | 91.94% | 86.93% | 1,787 / 2,282 | 27 min | 98.38% |
| Message | Balanced | 98.89% | 97.32% | 2,148 / 2,282 | 24 min | 98.26% |
| Message | **Message** | 99.86% | 99.40% | 2,247 / 2,282 | 21 min | Off |

For the sensor case 183,237/183,405 readings reached custody and 2,866/2,880 messages reached the destination. Mean optional tower charge was 112.13 ms per epoch. The second seed returned 280/284 requested proofs and delivered 99.91% of sensor offers. At 30% uplink loss and 15% page loss the first seed still delivered 99.40% of sensor offers, but uplink P95 went from three to twelve minutes. The [correlated fade experiment](qk-v1.md#what-the-stress-model-says) is more severe.

**Use receipts selectively.** A receipt bit in the request triggers the separate endpoint proof. For other private messages the default permits a short link echo and bounded delivery retries without a return object. On the message frame asking for proof on every message increased reverse downlink attempts from 2,768 to 26,305 and mean optional charge from 124.94 to 195.70 ms. It reduced verified return from 98.47% to 95.41%. Disabling all retries for unconfirmed messages reduced overall destination delivery to 90.44%. Use that option for replaceable information. Never infer destination delivery from tower custody.

## Timed wait

Give a quiet client a **turn on a shared schedule**. There is no permanent parked frequency. A turn can carry one reading directly or request more service in the same protected packet. A stable device keeps its ID and authorization. The high-rate allocation is separately renewable.

1. As an initial policy, offer parking after five unused epochs if there is no pending reliable traffic or subscription duty requiring that lane. A device may request it earlier. Include an unambiguous end epoch for active rights in the last grant. Agree the parked seat, capacity, generation and activation before relinquishing the primary. Missing feedback never grants a new right. If unresolved, stop at expiry and reacquire. Never reassign merely because the tower heard silence.
2. Use a seat table of 16, 32 or 64 positions, independent of the eight-bit ID. Fill empty seats without moving another client. A plan can be resized only by a signed transition. For S seats and K deterministic turns, seat r uses position `r mod K` when `epoch mod max(1,S/K) = floor(r/K)`. The tested sizes are powers of two. The next turn is predictable through page loss and restarts. Remain silent unless QK, page, authorization and generation are current. Reacquire after extended sleep.
3. Each turn is a fixed 220 ms SF9 slot for up to 64 B including protection. It follows both alternate banks in row `position mod 16` at offset `220 × floor(position/16)` ms from that bank boundary. Give every opportunity a distinct keyed hop stream. Infer the sole authorized owner. Keep one persistent parked receipt bit per client, adding 8 B to the page for the 64-client limit. Never reuse a freed lane's bit to acknowledge the former owner.
4. Resume with data on the next turn. No registration and no separate grant for a single reading. Request a primary with a backlog flag when a second object waits or sustained demand returns. Allocate a free compatible primary through a private grant after reconciling the parked sequence. Remain parked until cutover. Keep the old entitlement fenced against stale pages. Rate-limit repeated upgrades. Reserve admission for actual new clients and context changes.
5. Begin with **one turn per two parked seats** for service within six minutes between attempts. A pool with one turn per four seats is viable when delays are tolerable. At one per eight, a client gets only one attempt every 24 minutes and may have no retry before its deadline. An empty slot stays silent. A second owner cannot opportunistically infer permission from carrier sense.

The simulator holds membership fixed per run and prices the parked slots, data and receipt bitmap. The five-epoch threshold, state transfers, upgrade rate and allocation reuse are proposed operating rules. No extra throughput is credited to freed lanes. On the sensor workload, releasing 36 primary lanes saved 6.48 s. Eight parked slots cost 1.76 s, leaving **4.72 s per epoch**. Replacing a sparse 64-seat rotation with a 16-seat one at the same cost raised parked custody from 5,910 to 7,545 of 7,554.

### Simultaneous wakeup

The wake case puts one report on each of 64 parked devices in the same epoch, 24 times. Success must occur before the ten-epoch deadline. Random contenders redraw with bounded backoff. Simultaneous sends in one position all fail. Counts below include every colliding send across attempts.

| Slots / epoch | Policy | By +9 min | Received / 1,536 | Colliding sends |
|---:|---|---:|---:|---:|
| 8 | Rotate | 43.16% | 1,353 | 0 |
| 16 | Random | 20.12% | 927 | 4,003 |
| 16 | Hybrid | 42.58% | 1,348 | 1,343 |
| 16 | Rotate | 86.72% | 1,520 | 0 |
| 32 | Rotate | 98.31% | 1,536 | 0 |

The check seed gave 1,522/1,536 with 16 rotating turns and 984/1,536 random. The 32-turn result is a finite sample. Clock loss, nearby cells and common fading can still cause failures. **Clients needing immediate alarms should retain an active lane.** Quiet access can take minutes.

## Public traffic inputs

MeshCore contributes **volume estimates only**. No MeshCore routing, timing, acknowledgement, retry or delivery behavior is used. The simulator generates new QK arrivals from aggregate rates. There is no claim of matched paths, payloads or an over-the-air comparison.

- [RIPE 93, one receiver in Sofia](https://labs.ripe.net/author/fernandodpr/a-meshtasticmeshcore-bridge-at-ripe-93-what-i-built-what-it-measured-and-what-it-didnt/) reported 211 other channel messages and two forwarded test messages in about 115.37 hours. Model roughly **1.85 messages/hour** alongside 320 sensor reports/hour using the second example command with `--hours 24 --trials 12`. On the sensor frame this yielded 1,067/1,069 client deliveries and 111/114 proofs. The check seed had 96/96 proofs. The sample is too small to claim a guaranteed return rate.
- The same observer heard 147 packets/hour by day and 118 at night on MeshCore. Those counts can include relays and control. The `ripe-day` and `ripe-night` stress cases treat each observed packet as a separate one-way offer, distributed across 64 parked senders. At the day rate, 8/16/32 rotating turns delivered 60.58/91.01/99.59% of 84,852 offers. This deliberately stresses a cell that parks everyone. The `ripe-light` case uses the separate 197 Meshtastic packets over the observation window.
- The [Aspen load experiment](https://ve6slp.ca/projects/meshcore/load/) provides independent offered rates. Map its low phase of 0.10 requests/s and 0.10 extra packets/s to 360 private deliveries and 360 sensor offers per hour. The moderate phase maps 0.30 and 0.50/s to 1,080 and 1,800/hour. These are stress loads. The message frame delivered 51,171/207,008 private offers at low load and 51,033/622,389 at moderate load. **Only about 89 private deliveries/hour** survived in these overloaded cases. Its five positions × 20 epochs/hour give an absolute 100 attempts/hour before any returns or retries. Refuse excess work, aggregate sensor readings or change the frame before promising interactive chat.
- The [rural Meshtastic field study](https://www.mdpi.com/2079-9292/15/23/5445) logged 345 transmissions per configuration on a nominal 60 s aggregate cadence. Delivery varied from 159 to 321 as coverage changed. The `rural` case gives one near client three independent samples at each 180 s boundary. The sensor frame accepted 33,526/34,560 in the model. Balanced and message delivered 56.78% and 28.62%. Four primary opportunities per epoch matter for a concentrated source. These are synthetic cadence results. They do not replicate terrain, radio links or measured field delivery.
- The [multi-floor Meshtastic experiment](https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/cmu2.70221) observed 397/400 with a favorable intermediate relay versus 154/400 direct in a specific indoor setting. Use these as evidence of path sensitivity. Do not transfer the improvement to a QK collector. Measure joint misses on the actual paths.

## Regional use

Independent local PPS makes aligned starts possible even when towers exchange no time. Keep the secret hop sequences independent by region, tower and role. Do not coordinate channel exclusions, assume orthogonal spreading factors or infer a clean channel from one local receiver. Keep one qualified serving binding. Forward one copy per interested cell with a bounded lifetime. Test collector routes and asymmetry before adding a new tower.

The `--region` test probes every sensor primary and quiet slot over 120 epochs, 18,240 probes per case. It assigns independent uniform centers to same-template neighbors as a surrogate for keyed hopping. Count a probe if at least 10% overlaps at the same or an adjacent center. With four one-third-active neighbors, exposure was **5.96% aligned** and **0.31% with a 90 ms data-row displacement**. At full occupancy it was 17.40% and 0.88%. A 3.2 s displacement separated the tested rows completely. All neighbors here share one displacement relative to the probe. They can still collide with one another.

This tests geometry with 40 B active packets and 64 B parked packets. Timing, pages, access, fallback sends, capture, external users and radio blocking are excluded. Longer payloads can undo a short displacement. Treat the unused part of each row as room to test different starts under applicable rules. Never rely on this experiment as RF isolation or regulatory approval.

## Reproduction and limitations

```sh
python3 -B tools/qk_scenarios.py --benchmark
python3 -B tools/qk_scenarios.py --benchmark --seed 83171
python3 -B tools/qk_scenarios.py --region
python3 -B tools/qk_scenarios.py --region --seed 83171
python3 -B tools/test_qk_scenarios.py
```

Each fixed benchmark emits 58 JSON lines. Each region run emits 36. These modes take only the seed into account. The regular CLI defaults to four 12-hour runs, so its percentages will differ. Code and documentation are MIT. Original derived results are CC BY 4.0, Jonathan Yantis. External sources retain their own terms.

- The fast simulator links client FIFO arrival, selected access, local custody, uncongested IP transfer, destination service and optional return. Each source has four waiting items plus one outstanding per allocated lane or parked seat. The ten-epoch lifetime starts at generation. Unresolved work is counted at cutoff without draining. A real device needs reconciliation before abandoning an unconfirmed counter.
- Poisson offers are uniform within the chosen active or parked cohort. Message senders must have SF7 capacity. If a chosen cohort has no eligible message source the model chooses from all SF7-capable clients. Downlink assumes SF7-capable recipients, sufficient separate reply opportunities, 95% page × 94% packet success and 90% return uplink success. The [delivery model](qk-delivery.md#experiment-boundaries) gives the full retry and multicast assumptions. Acknowledgement uplinks and terminal echoes are counted separately from offered-source RF. Uplink RF totals exclude those replies. Queue contention for them and actual simultaneous BLE traffic remain unmodeled.
- Active uplink errors in the quick runner are independent, with retransmission on the next available explicitly negative turn. It reserves the fallback banks but leaves range transitions, correlated fades and expanded ownership to [the detailed radio study](qk-v1.md#what-the-stress-model-says). The quick model does not reproduce acquisition, packet capture, sub-epoch queuing, field propagation or timing. Do not multiply percentages across the studies or present their results as field reliability.
