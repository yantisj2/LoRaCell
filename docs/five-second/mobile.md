# LoRaCell 2G (TDMA) · Five-second service with three mobile towers

**Use two service radios on each mobile tower and give both gateways a direct path to dispatch for the 48-client pilot.** Each tower has one client radio for two packs of eight and one dedicated feeder radio. A third radio splits local access. It cannot add capacity on the two municipal links beyond the fixed gateways.

The direct path assumes a separate, reliable connection at each gateway. It still uses the lossy mobile radio feeder. If only municipal capacity is available, keep team tracking local and restrict enrollment. None of the shared configurations qualified for 48 clients, even when we restricted dispatch to leaders. The study does not establish a smaller safe enrollment limit.

## Paired comparison

Each row covers eight seeds, 6,528 planned addressed turns and 288 points. For handovers, the time is from the boundary crossing to the first new leader fix at the desk. Track freshness measures time with a fix no older than 60 seconds. A row passes the TAK tests only when the addressed, position and point criteria all hold in that run.

| Path and loss | Radios per tower | TAK passes | Receipt by 60 s | By expiry | Receipt p95 | Gateway p95 | Pack transfer p95 | TAK TX s/h | Peak mobile site s/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Adaptive shared, normal | 2 | 0/8 | 91.77% | 98.19% | 88.8 s | 142.6 s | 152.5 s | 5,243 | 1,159 |
| Adaptive shared, normal | 3 | 0/8 | 92.00% | 98.24% | 87.6 s | 137.5 s | 132.6 s | 6,352 | 1,541 |
| Adaptive shared, higher loss | 2 | 0/8 | 89.80% | 98.18% | 97.8 s | 192.6 s | 227.5 s | 5,010 | 1,094 |
| Adaptive shared, higher loss | 3 | 0/8 | 90.33% | 98.07% | 97.6 s | 192.6 s | 182.5 s | 6,069 | 1,464 |
| Direct, normal | 2 | 8/8 | 99.98% | 100% | 25.4 s | 27.6 s | 21.2 s | 5,559 | 1,305 |
| Direct, normal | 3 | 8/8 | 100% | 100% | 24.5 s | 26.4 s | 16.9 s | 7,256 | 1,883 |
| Direct, higher loss | 2 | 8/8 | 99.34% | 99.98% | 38.4 s | 56.5 s | 31.8 s | 5,236 | 1,204 |
| Direct, higher loss | 3 | 8/8 | 99.43% | 100% | 36.5 s | 52.3 s | 31.8 s | 6,775 | 1,748 |

The third radio with direct dispatch added roughly 30% aggregate transmit time. It returned seven more receipts in the first minute across 13,056 plans. It exceeded the previous 1,800 transmit-seconds per rolling hour per tower planning budget in all eight normal runs. The two-radio option stayed within budget in all 16. That budget is a planning assumption.

With two radios and direct dispatch, 13,012 messages confirmed in one minute and 13,055 before expiry. One status receipt expired under higher loss on seed 61305. All 192 HELP and 192 CANCEL receipts returned by 60 seconds. All 576 points reached everyone by expiry. The weakest track was leader 9 at viewer 46, fresh for 96.78% on higher-loss seed 61343.

## How the shared path adapted

The two gateway links together can carry at most 96 whole 48-byte records per minute when available. The 48 field clients offer 216 position updates per minute, before messages, points and retries. Some updates are lost, superseded or retained locally. Even the combined space is optimistic because each moving tower can use only its current gateway.

| Minutes | Sensor offers/h | Spare uplink records/min, combined | Leaders fresh at desk | Other 42 fresh at desk |
|---|---:|---:|---:|---:|
| 0–30 | 8,320 | 78.1 | 81.27% | 29.26% |
| 30–60 | 24,960 | 55.4 | 83.01% | 18.96% |
| 60–90 | 24,960 | 46.7 | 55.63% | 12.70% |
| 90–120 | 8,320 | 67.1 | 88.52% | 25.67% |

These are two-radio, higher-loss adaptive runs. Hourly check-ins, shifting municipal message demand and gateway attachment all changed during this sequence. The rows describe the combined effect. The second hour started with check-ins while sensors were still busy.

- With higher loss and two radios, local teammate freshness remained 99.39%. Remote leaders at other packs averaged 66.51%. Desk leader freshness improved from 14.41% with fixed forwarding to 77.11% with adaptive prioritization. Nonleader freshness fell from 27.88% to 21.65%. The worst adaptive desk track was client 26 at 12.92% on seed 61305.
- Sending only leaders to dispatch raised their average to 88.97% but the weakest remaining required track was at 69.93%. No shared variant met the per-run addressed test or the per-viewer freshness test, even excluding nonleader desk tracks from that freshness check.
- In the two-radio comparison across both conditions, emergency priority brought 192/192 HELP and 192/192 CANCEL receipts back by expiry, versus 187 and 182 with adaptive service. Timely check-ins fell from 686 to 454 of 1,536. Only 306/576 points reached everyone by expiry versus 411. The three-radio emergency variant still lost one HELP confirmation. The queue policy is an exploratory tradeoff.
- Holding packs on their original towers while continuing gateway handovers did not restore the shared service. All eight higher-loss adaptive controls failed. The corresponding eight direct controls passed.

## What happened to ordinary traffic

Across eight TAK-off municipal runs, 106,537/135,096 ordinary turns were confirmed by 60 seconds and 133,944 by close. Six of eight reached 99% by close. Alarms reached 3,071/3,072 by 180 seconds. Timely readings were 200,611/266,240, and regional reach was 44,812/50,779 within a minute.

In eight paired replays with adaptive traffic, ordinary counts and delay histograms matched exactly when extending a packet did not change its loss chance. A sensitivity test gave otherwise successful extended parcels a further 5% chance of loss. **Three of eight** replays then breached the ordinary protection limits. Regional listener reach fell by 2.17 and 2.38 percentage points with two radios on seeds 61319 and 61330, and by 3.29 points with three radios on 61319. There were no additional late or missed alarms. The sensitivity is one way and has no field calibration. Direct dispatch bypasses the municipal queues by assumption. Physical coexistence remains open.

[Methods and replay](mobile-methods.md) · [Profiles](data/mobile/profiles.csv) · [Individual trials](data/mobile/trials.csv) · [Five-minute intervals](data/mobile/intervals.csv) · [Municipal replays](data/mobile/municipal.csv)
