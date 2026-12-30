# Mixed traffic with 30-second standby

Offline simulation · Jonathan Yantis · MIT · Generated data CC BY 4.0

**Check the serving grant every 30 seconds in standby. Listen every 10 seconds for nine beats after private activity. Extend to eighteen beats when the same two clients exchange messages in both directions.** Keep the four-beat uplink lease and let it lapse independently. The hold timer controls listening. It grants no exclusive slots.

The [tower capacity sweep](qk-cell-load.md) uses this 90 / 180 configuration as the default with the one-byte paging mask.

## How the transition works

- Begin the short hold on a new outgoing private post or a newly decoded incoming private post. A decoded private upload also establishes readiness at the serving tower. Renew the long hold if the same peer was active in the opposite direction within the last eighteen beats. Count complete beats after the triggering beat. Never shorten an unexpired timer. A short or long indication in the protected uplink header is a proposed bit allocation.
- A local event wakes a sender for the next beat if it missed the current grant. Prior admission, a current authenticated map and the timing gate still apply to TX. A page or missing feedback cannot authorize a transmission. The tower uses only a decoded private upload to infer that the peer can receive outside its appointments. A downlink by itself gives no such assurance.
- After expiry return to the negotiated phase of the three-beat paging cycle. Sensor reporting and pending uplink work may require extra grant checks. Neither telemetry, duplicate incoming payloads, nor multicast refreshes the private hold. Live subscribers monitor their ordinary windows independently. No new keepalive, positive endpoint receipt or promotion-only uplink is required.
- The [one-byte selector](qk-idle.md) can name a single seat with bit 7 clear. With bit 7 set, the other bits select any subset of seven groups by seat position modulo seven. An empty mask means idle. Only clients due that beat act on it. They listen to that beat's data windows and pay for false wakes. Only valid private traffic extends the hold. The protected payload remains individually addressed.
- A page decision uses traffic already at the tower when it prepares the grant. An unselected sleeping recipient waits in the same queue as other jobs, retaining the original expiry. A first private send to a paged client schedules two additional blind copies, three beats after the first attempt and six beats after the second. Normal service and page availability may delay those copies. Active recipients retain the [focused plan's copy rules](qk-slots.md). The existing group traffic, shared recovery positions and relay turns remain in the timeline.

## Choosing a hold time

The main comparison covers 19,198 local messages, including 3,204 conversation openers and 15,994 follow-ups. The sender and recipient are both eligible for standby. Each row pools the same eight four-hour populations. Deadlines count all offers. The p95 uses successful first receptions. The opening message of an exchange may find the recipient active from another exchange.

| Hold in seconds | Follow-ups by 10 s | All by 10 s | All by 60 s | p95 seconds | RX s/client-hour |
|---|---:|---:|---:|---:|---:|
| 0 | 20.78% | 19.82% | 87.65% | 108.14 | 50.08 |
| 20 | 35.00% | 32.04% | 91.71% | 75.01 | 54.30 |
| 40 | 43.85% | 39.73% | 93.49% | 67.15 | 57.45 |
| 60 | 50.73% | 45.78% | 94.00% | 64.42 | 60.99 |
| 90 | 57.23% | 51.81% | 94.98% | 59.48 | 65.93 |
| 120 | 58.43% | 53.03% | 95.12% | 58.39 | 71.09 |
| 180 | 59.49% | 54.54% | 95.68% | 55.05 | 81.05 |
| 40 / 120 | 53.46% | 48.65% | 94.59% | 61.97 | 58.34 |
| 60 / 180 | 55.81% | 51.26% | 94.79% | 60.77 | 62.19 |
| **90 / 180** | **58.49%** | **53.57%** | **95.47%** | **56.44** | **66.75** |
| Continuous | 60.69% | 61.30% | 95.98% | 52.00 | 274.27 |

At 90 / 180, the client fleet eligible for standby averaged 167 grant checks per hour and spent 9.2% of beats in the active state. Receiver windows were 75.7% shorter in aggregate than continuous service. The reduction against fixed 120 seconds was 4.16–4.48 s/client-hour in all eight populations. The difference in follow-up success against 120 seconds was small and varied in sign. Use fixed 90 seconds if per-peer history is too costly.

The largest penalty was at the start of a conversation. Only 29.00% of openers arrived within 10 s, with median 18.09 s and p95 64.52 s. Continuous listening gave 64.33%, 4.19 s and 49.88 s respectively. For time-critical incoming traffic, offer continuous service while the user is available.

## Other traffic and reliability

The 90 / 180 option delivered 19,177/19,198 venue offers by cutoff. Continuous listening delivered 19,183. Across the network weak private reception fell from 96.86% to 96.48% of 19,422 offers, and weak private reception by 10 s fell from 47.38% to 25.84%. The extra late loss was mostly at the listener. Always extending the hold to 180 seconds after even one-way activity below 10 dB estimated margin gave 96.54% at 71.64 s/client-hour. A longer timer cannot wake an idle client before the next page.

| Main workload | Continuous | 90 / 180 |
|---|---:|---:|
| Sensor delivery to core | 98.39% | 98.38% |
| Weak sensor delivery to core | 93.87% | 93.89% |
| Regional listener reception | 99.23% | 99.25% |
| Event listener reception | 99.15% | 99.22% |
| Weather listener reception | 99.04% | 99.06% |
| Site LoRa TX, s/h | 203.54 | 211.30 |
| Relay retries over 32 network-hours | 14,598 | 14,571 |

Paging shifted work to towers through blind repetitions. No chat or reading relay queue drops occurred in the main 90 / 180 run. Nine accepted parcels still awaited acknowledgment at cutoff and 29 were outstanding without a recorded decode. The busiest rolling site hour reached 452.78 s. These counts exclude QK, client TX and BLE from the site budget.

Four paired populations per sensitivity test produced the following results.

- With pauses up to 180 seconds, 90 / 180 raised follow-ups by 10 s from 49.80% at fixed 90 s to 58.02%. All four populations improved. Fixed 180 s reached 58.07% at 82.19 RX s/h, against 67.80 for 90 / 180.
- Across four LoRa hops and the IP core, 90 / 180 delivered 39.13% of follow-ups in 10 s and 99.92% of all 9,598 offers by cutoff. The median opener took 25.68 s. Both directions count. The continuous comparison reached 41.57% of follow-ups in 10 s.
- With 128 possible venue senders, 90 / 180 reached 41.26% of all offers in 10 s. Continuous service reached 62.37%. At a matched fixed 90 s hold, replacing a single-address page with the cohort mask cut venue p95 from 147.90 to 59.30 s. RX time rose from 58.30 to 60.15 s/client-hour. Both selectors let selected clients monitor the whole beat in this test.

## Scope and reproduction

The [standby simulator](../tools/qk_standby.py) ran 236 distinct four-hour trials, including controls and sensitivity cases, totaling 944 simulated network-hours. The 24-site region has 1,728 admitted clients, SR/MR/LR cells, independent PPS, IP core links and two-radio extensions with a 28 ms close BLE transfer. Retain the 60 s full schedules, signed compact snapshots, four custody ACK opportunities, 30 ms data guards, 5% relay erasure and zero added link gain. All weak clients simultaneously miss six consecutive grants every half-hour, or three for the wide test. Natural RF losses continue.

The regular four venue speakers in the original traffic generator are also subscribers. To exercise standby, the pairs and remote tests replay the venue private offer count as alternating exchanges of up to six posts between randomly chosen non-subscribers. These are synthetic conversations. Replies are offered even after missed messages to hold demand constant. Starts are uniform within the two-hour surge allowing the exchange to finish. Gaps are sampled uniformly from 5, 10, 15, 20, 30, 45, 60 and 90 seconds. The longer-pause case uses 5, 10, 20, 30, 60, 90, 120 and 180 seconds. These tests include three-minute sensing, background private messages, regional and event chat, weather and relay traffic. The wide case keeps the original 128-seat offer mix and variable sensor demand.

Treat all 864 subscribers to any live feed, including weather, as continuously monitoring normal windows. Report RX time only for the other 864 clients. The estimate charges one QK packet and maximum current grant per check, feedback grants, durable pages after reporting, and all potential cell data windows on active or paged beats. A successful private upload also budgets that whole beat of listening. A client that needs additional acquisition, clock tracking, startup time or missed-map recovery may need more. RF eligibility still uses the existing three-observation channel model. This is scheduled window time, without a measured sleep clock, current draw or battery model. The simulation assumes stable associations and does not qualify firmware or verify application-level receipts.

The comparisons use matched offers and shadow paths. Exact packet noise draws can change when service order changes. They cannot establish a universal optimum. Timer codes −1 through −5 select continuous, 40 / 120, 60 / 180, 90 / 180 and the additional margin rule respectively. Positive numbers specify fixed seconds. Use a new directory with `--save` to keep trial records and `--read` for a replay.

```bash
seeds=(1710 1711 83171 83172 1953 2492 3781 9440)
python3 -B tools/qk_standby.py pairs --seeds "${seeds[@]}" --timers 0 20 40 60 90 120 180 -1 -2 -3 -4 -5
python3 -B tools/qk_standby.py pauses --timers 40 60 90 120 180 -1 -2 -3 -4
python3 -B tools/qk_standby.py remote --timers 0 20 40 60 90 120 180 -2 -3 -4 -1
python3 -B tools/qk_standby.py wide --burst 3 --timers 0 20 40 60 90 120 180 -2 -3 -4 -1
python3 -B tools/qk_standby.py wide --burst 3 --selector single --timers 90
python3 -B tools/qk_standby.py pairs --selector single --timers 90
python3 -B tools/qk_standby.py dense --timers 90 -1
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
```
