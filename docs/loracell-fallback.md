# LoRaCell 2G (TDMA) · Shared fallback for critical sensors

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

**QK-TDMA candidate · Offline experiment**  
Jonathan Yantis · MIT · [Simulation data](loracell-fallback.csv) CC BY 4.0

A single shared SF10 slot recovered 21 of the 83 missing alarms in aggregate. Three shared opportunities recovered 30. The best conditional design delivered **3,053 of 3,072 alarms within three minutes (99.38%)**. It needs a fresh timing observation from a stronger signed control packet. This is an unqualified receiver capability. The same radios using the existing QK timing gate reached **98.27%** with three opportunities. Neither met 99.9%.

## Where delivery stops

The [protected-service baseline](loracell-spare.md) has two priority clients per cell. Keep the same clients, paths, power, shadowing, ordinary demand, grant outages and district collectors. No placement screen or link-budget increase is used. The main comparison covers eight seeds, 704 alarms from initially weak clients and 2,368 from other clients. The main deadline is 180 seconds from generation to district collector. A tower upload alone earns no delivery credit. Only private messages have endpoint receipts.

Thirty-nine alarms from weak senders had **zero beats with both valid timing and an authenticated current grant** while the alarm was live. For 35 of them every beat lacked timing or fell in a forced outage. The count even allows the two partially available beats and ignores forwarding delay. With that gate, perfect uploads and forwarding could achieve at most 3,033/3,072 (98.73%) overall or 665/704 (94.46%) among weak senders in this cohort. A 99.9% result permits three misses overall and zero among these weak senders.

### Main results

The 24-cell network has 1,296 clients, 36 radios, 25,920 periodic samples/h, multicast, a target of 12,852 ordinary private turns/h and 5% independent trunk erasures. Eight synchronized incidents/h add 192 alarm readings and 192 urgent private posts per hour. The backhaul is entirely LoRa between sites. Only co-located boards use Wi-Fi.

| Shared access policy | By 60 s | By 180 s | Weak by 180 s | Missed | Ordinary delivered/h | Ordinary receipt by close |
|---|---:|---:|---:|---:|---:|---:|
| Existing protected service | 94.92% | 97.30% | 88.21% | 83 | 12,363 | 95.35% |
| Alternate ownership each beat | 95.90% | 97.75% | 90.20% | 69 | 12,339 | 95.18% |
| One shared opportunity | 96.45% | 97.98% | 91.19% | 62 | 12,346 | 95.24% |
| Two shared copies | 96.55% | 97.98% | 91.19% | 62 | 12,339 | 95.20% |
| Three shared copies | 96.78% | 98.27% | 92.47% | 53 | 12,358 | 95.33% |
| Two plus a repeated grant, existing timing | 96.65% | 98.11% | 91.76% | 58 | 12,361 | 95.39% |
| Early timing and grant every 30 s, three copies | 97.85% | 98.99% | 95.60% | 31 | 12,352 | 95.30% |
| Early timing and grant every 10 s, three copies | **98.50%** | **99.38%** | **97.30%** | **19** | **12,378** | **95.47%** |
| Second timing and grant in MR/LR | 98.47% | 99.38% | 97.30% | 19 | 12,363 | 95.41% |

**Chat cost.** All original chat, private receipt, sensor and trunk positions remain scheduled. Recovered traffic still competes on the trunk. With early ten-second control, ordinary delivered turns/h rose by 15 in aggregate, with seed differences ranging from −64 to +104. Ordinary ten-second delivery changed from 26.54% to 26.39%. Ordinary receipt completion changed from 95.35% to 95.47% and urgent receipt completion from 99.09% to 98.83%. The evidence supports similar throughput at this offered load. It cannot establish a zero-cost guarantee or a new saturation limit.

**Reliability limit.** All 19 misses with early control were on access. Aggregate delivery ranged from 97.40% to 100% across seeds. The 704 weak alarms came from repeated events on a small set of correlated links. The overall result needs 16 more delivered alarms to reach 99.9%. Giving two ordinary-timing copies a 30-minute lifetime yielded 99.32% by that longer deadline. With the early control experiment, a separate 30-minute run reached 99.41% by three minutes, 99.74% by ten and 99.87% by thirty. Four alarms were still missing. Extending the lifetime changes queueing and does not satisfy the original deadline.

## What the shared slots cost

The [simulation](../tools/loracell_fallback.py) inserts receive windows into gaps on the access radio. It conservatively blocks every feeder turn, even for unselected spokes. Simultaneous operation with other cell classes and isolated trunk radios retains the regional study's channel isolation assumption. Each alarm copy costs 209.408 ms of LoRa TX at SF10, BW500, 64 bytes, with a 30 ms guard. Each scheduled opportunity occupies 239.408 ms per ten-second beat on that class's radio. Empty windows cost receiver time. A three-position pool occupies up to 258.56 receiver seconds/h at a listening site.

* One, two and three shared copies added 9.84, 18.22 and 26.16 **client TX seconds per regional hour**. Use one opportunity for efficiency or three to favor delivery. The second alone gave little benefit. Add up to three positions per cell, shared across both priority clients. The count does not increase with membership.
* Only admitted priority alarm events use the pool. The client chooses it with estimated margin below 6 dB or after 20 seconds pending. The first decision uses the beat boundary. A standard protected or ordinary attempt can still deliver an event sooner. Both clients can claim a free shared window. Simultaneous transmissions collide. After a failed attempt two of every six beats separate their retries by seat parity. The split variant applies this rule on every retry. No client learns another client's pending state.
* All blind copies are charged even after an earlier decode. The tower forwards once and the client falls back on the following beat if custody was unsuccessful. As in protected service, modeled custody resolution assumes the next result is known. A wire design must bind that result to a sender and message, suppress duplicates and recover missed feedback.
* The recovery packet is a proposed 96-byte signed, authenticated timing and grant snapshot at SF10 with a 90 ms guard. The trial budgets 64 signature bytes, 16 protection bytes and 16 common bytes. Full schedules remain every 60 seconds. The tower transmits the snapshot on a fixed cadence in cells with a marginal priority client even when there is no alarm. It has no way to know who is waiting. Only an admitted client with the expected cell context and a successful decode can use this permission for the current alarm train. Forced outages still prohibit transmission.
* A single snapshot costs 295.424 ms of RF, or 106.35 TX seconds/h per participating tower every beat and 35.45 every third beat. The early ten-second schedule added 997.06 tower TX seconds/h across the 24 cells. Peak site TX rose from 581 to 684 seconds in the rolling hour plus one beat. Adding a second snapshot in MR and LR raised that peak to 796 seconds without recovering another alarm in the main test.
* The timing experiment assumes a decoded snapshot supplies sufficiently accurate time for those positions. It includes normal fading, noise and control loss, with no path gain. Validate acquisition, holdover and the 5 µs bound on hardware before granting this authority. The grant-only control variant retains the original timing requirement. A failed or stale observation gives no new access.

The public keyed fixture selects distinct extra centers outside the current local schedule and adjacent timing centers. Adjacent extra sets are disjoint. Every modeled extra TX is under 400 ms. The fixture does not prove aggregate dwell compliance, geographic frequency isolation, co-site receiver blocking or regulatory permission. The simulation retains the existing independent per-packet noise model, common slow shadowing and six consecutive missed grants per half hour on weak clients.

## Bursts and other loads

| Matched cases | Seeds | Baseline by 180 s | One shared slot | Early 10 s control and three copies |
|---|---:|---:|---:|---:|
| 30 incidents/h, full receipt policy | 8 | 96.67% | 97.40% | 98.94% |
| 30 incidents/h, economical receipts | 4 | 95.68% | 96.48% | 98.35% |
| Both alarms at once in a cell | 4 | 96.22% | 97.01% | 98.96% |
| 15% trunk loss | 8 | 97.20% | 97.69% | 99.38% |
| 8,280 ordinary private turns/h | 4 | 96.03% | 96.55% | 98.70% |

At 30 incidents/h, 11,520 alarms were scored across eight full-policy seeds. The early timing design delivered 95.38% of the weak subset. Ordinary chat fell from 12,103 to 12,079 deliveries/h (−0.20%), and ordinary receipt completion moved from 92.66% to 92.47%. Periodic collection was 97.36% versus 97.42%. Multicast listener delivery was 98.69% versus 98.63%. Use matching seeds for comparisons, especially when changing the number of seeds or the receipt policy.

To test actual contention, merge adjacent alarm times within each site so both authorized clients fire together. Retain both original readings, their senders and the private traffic. In this four-seed test, sharing one initial opportunity and alternating every subsequent retry reached 97.20% with 40 colliding transmissions, versus 97.01% with 72 collisions using partially separated retries. Ordinary receipt completion went from 95.435% in the baseline to 95.429% with alternating retries. Alternating ownership even on initial attempts avoided collisions but delivered 96.55%. The early control variant reached 98.96% with 444 colliding transmissions, including repeated copies, and ordinary receipts at 95.18%. Collision counts cover all four hours per run. Cell populations with more than two priority clients need further tests.

## Reproduction and limits

The 35 cases comprise 236 four-hour regional simulations. Score the middle two hours, with an hour on either side. The results include 472 scored regional hours. Matched seeds retain the client assignments, ordinary dialogue offers and weak-client shadow traces. Packet draws and causal replies can diverge. Chat throughput is the count delivered from the ordinary opener cohort divided by its scored hours. Replies wait for decode, planned replies that cannot start still count against the percentages and the conversation closes one hour after the opener. The regular sensor and multicast denominators are separate.

The CSV's `alarm_180` and `edge_alarm_180` are all and initially weak alarms at three minutes. `alarm_done` and the gate diagnostics use the stated lifetime, including in the two `long-` rows. `normal_gate_ceiling_pct` is the ordinary timing and grant upper bound, including in the rows testing a different timing source. `sync10` and `sync30` put a single rescue opportunity after a late control packet for clients missing ordinary authorization. `early` and `sparse` put that packet before three opportunities at 10 s and 30 s cadence. `dual` adds the second MR/LR recovery packet and one more opportunity for clients missing the first. Full-run extra TX totals include all sites, even though multiple towers transmit concurrently.

Use Python 3 from the repository root. Keep the cache specific to this model version.

```sh
runs=$(mktemp -d)
python3 -B tools/loracell_fallback.py --study --workers 6 --cache "$runs" > /tmp/loracell-fallback.csv
python3 -B tools/loracell_fallback.py --study --per-seed --cache "$runs" > /tmp/loracell-fallback-seeds.csv
python3 -B tools/loracell_fallback.py --policy pool --episodes 30 --service economy --seeds 1710
python3 -B tools/loracell_fallback.py --policy early --loss 15 --seeds 1710
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
shasum -a 256 -c docs/qk-cell-v1.sha256
```

The [tests](../tools/test_qk_fallback.py) cover all 18 beat shapes, the fixed full-schedule period, duplicate suppression, same-cell collisions, sensor accounting and extra hopping positions. This is an extension of the [regional study](loracell-regional-baseline.md), separate from [frozen v1](qk-cell-v1.md). No firmware or hardware change is required to reproduce it.
