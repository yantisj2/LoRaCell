# LoRaCell 2G (TDMA) · Five-second service for mixed traffic

**Pilot one default calendar. Keep municipal traffic first, then use leftover room for TAK.** Leave the ten-second authorization clock intact. Give each outer site an uplink and downlink opportunity every five seconds, even when no crew is enrolled. The five seconds describe access to the link. A message can still need multiple links and retries.

The proposed profile met the measured TAK and coexistence criteria in 79 of 80 runs. **70 of 80** also returned receipts for at least 99% of all ordinary planned messages by the conversation deadline. I would pilot it where faster routine service matters and keep the current schedule selectable. I would hold a general rollout until the busy-network misses, weak field links and physical timing have been tested. Operator preference has not been surveyed.

## What operators would see

Use a single five-second setting. An operator authorizes a crew and its permitted audience. Show the actual dispatch audience, the age of each position, and a clear unavailable state. Test for capacity before accepting a session. Leave regular sensors on their three-minute schedule.

| Available space on the two field routes | Dispatch gets | Field users get |
|---|---|---|
| Any direction below 12 spare records/min | No new TAK session | Ordinary LC continues |
| Every direction at least 12, either uplink below 32 | Two leaders | Five teammates and the other leader per person, check-ins, messages and points |
| Every direction at least 12, both uplinks at least 32 | All 12 authorized tracks | The same team service |

A record here is 48 bytes. Count whole records after ordinary traffic, including headers, on the most constrained link over the preceding 30 minutes. Six people per site generate 24 position records a minute. The full threshold leaves eight positions per minute for messages and recovery. In both active tiers each person offers a fix every 15 seconds. Under pressure the desk loses ten tracks. No crew member loses a local teammate from the intended audience.

The thresholds are trial settings. The simulation chose once at admission and held the audience fixed. All 80 routes qualified for at least the leader tier. The lower cutoff has unit tests only. Do not infer automatic mid-incident recovery or assume all 12 are always authorized. The trial also preselected field locations with at least 16 dB of modeled margin.

## What changed for ordinary users

Each row covers 12 matched runs, 24 scored network hours, three hub layouts and four seeds. Read each pair left to right, from the previous 28-radio schedule rerun with stable repair order to the proposed five-second calendar with TAK active. Delivery percentiles include missing plans in the denominator. Confirmation means a receipt returned to the sender.

| Background | Ordinary turns/h | Outer-route median delivery, s | All DM delivery p95, s | Receipt by 60 s | Confirmed by close | Runs ≥99% | Network TX, s/h |
|---|---:|---:|---:|---:|---:|---:|---:|
| Light | 655.5 | 15.7 → 15.7 | 40.6 → 40.5 | 91.86 → 92.49% | 99.94 → 99.92% | 12 → 12 | 5,027 → 5,432 |
| Event | 5,630.25 | 19.5 → 15.7 | 77.7 → 83.3 | 84.86 → 85.20% | 99.82 → 99.80% | 12 → 12 | 8,156 → 8,518 |
| Busy | 8,439 | 23.6 → 19.5 | 160.0 → 167.4 | 77.64 → 78.55% | 99.16 → 99.06% | 8 → 9 | 9,408 → 9,772 |
| Heavy sensors | 655.5 | 18.0 → 15.7 | 43.2 → 40.7 | 91.84 → 92.32% | 99.96 → 99.99% | 12 → 12 | 5,357 → 5,808 |
| Mixed municipal | 8,439 | 24.4 → 20.0 | 159.8 → 166.5 | 77.60 → 78.30% | 99.14 → 99.14% | 9 → 9 | 9,720 → 10,130 |

**Connection to the saved pre-ATAK study.** The published busy 28-radio service scored 157,203/202,536 by 60 seconds and 200,876 by close, with 9/12 runs clearing 99%. The new schedule scored 159,091 and 200,639 on the same planned messages. That is 1,888 more early confirmations and 237 fewer by close. The rerun above uses a stable order for tied repairs. Its results differ slightly from the saved edition. [Check the 12 fingerprints and counts](data/service/saved-busy.csv).

### Mixed municipal load

- The five-second calendar improved the outer-route median in 12/12 pairs and one-minute receipt counts in 10/12. It increased network TX time by 1.51% before TAK. Adding TAK cost 263 more transmit-seconds per hour, another 2.67% relative to the five-second calendar alone. Total cost was 4.22% above the previous schedule. These sums cover many radios and clients.
- Of 202,536 planned turns, 746 were blocked and 200,793 confirmed by close, four fewer than the earlier schedule rerun. Regional deliveries within 60 seconds slipped from 68,000 to 67,645 of 76,323 intended listeners. Worst ordinary result was 16,603/16,848 confirmed on the line, seed 61305.
- Of 599,040 scheduled readings, 443,621 arrived under 180 seconds (74.06%) and 95.41% eventually arrived in the model. Critical reports reached 4,605/4,608 by 180 seconds on both schedules. The separate heavy-sensor load lost one extra timely alarm relative to the earlier rerun, on line 61330. TAK caused no further change relative to the same five-second schedule.
- A controlled ten-second interval on the new calendar gave a 25.7 s outer median and 76.56% early confirmations. Plain five seconds gave 19.8 s and 78.55% but missed five alarms. Allowing a five-second retry for pending alarm parcels reduced that to three and raised final confirmations by 76. This modest trade favors municipal use. The heavy-sensor arm gained no such alarm improvement.

### How much TAK fits

| Primary runs | Weaker uplink, spare records/min | Dispatch tracks | TAK receipt p95 | Worst assigned track ≤60 s old | Runs passing measured TAK and coexistence tests |
|---|---:|---:|---:|---:|---:|
| Light | 40.5–41.9 | 12 | 33.1 s | 97.65% | 12/12 |
| Event | 36.4–40.2 | 12 | 35.0 s | 97.03% | 12/12 |
| Busy | 34.1–38.5 | 12 | 34.2 s | 96.50% | 12/12 |
| Heavy sensors | 28.6–29.7 | 2 | 35.0 s | 96.08% | 12/12 |
| Mixed municipal | 24.4–28.8 | 2 | 38.1 s | 96.51% | 12/12 |

Forcing all 12 tracks to dispatch after the same observation period met freshness targets in **0/12 mixed municipal** and **5/12 heavy-sensor** runs. Worst tracks were fresh only 88.49% and 93.56% of the time. Reducing the dispatch audience cleared the targets in 24/24. A different design that took one regular access wave for TAK failed the ordinary coexistence test in 12/12 mixed municipal trials. Timely sensor collection fell 1.50 percentage points.

Across 60 primary runs and 20 additional ring runs, dispatch received the full tracking service in 48 runs and leaders in 32. The following counts apply to that selected audience.

- 21,032/21,120 addressed messages confirmed within 60 seconds and all by 180 seconds. All 320 HELP and 320 CANCEL receipts returned within a minute. These are endpoint receipts. Human response and emergency procedures were outside the experiment.
- 5,747/5,760 point recipients were reached within a minute and 959/960 points reached all six viewers by expiry. Event ring 61359 reached 66/72 by 60 seconds and completed 11/12 posts by expiry. This was the only measured TAK failure.
- The worst assigned track was leader 1 at viewer 10 on heavy-sensor ring 61330, fresh for 96.08% of scored time. There were 460,800 scheduled fixes, including 2,743 opportunities used for pending messages. The desk accepted 237,798 of 307,200 intended position updates. Coalescing and loss make freshness different from packet delivery.
- Ordinary counts and delay distributions matched the five-second TAK-off pairs in all 80 trials. The simulator isolates the added traffic and holds the original loss process fixed. This outcome depends on those assumptions.
- Ordinary confirmation fell short of 99% for both busy and mixed municipal on all three graphs with seed 61305, plus busy ring 61343 and 61356 and municipal ring 61343. Even with 70/80 meeting both sets of targets, just 64/80 also had zero late or lost alarms.

## Before field rollout

First address the long delays in the busy towns and replay the failed event burst. Test changing capacity after admission, weaker clients, independent loss of longer parcels, concurrent radios, and outages. The [48-client follow-up](mobile.md) tested shared and direct dispatch with mobile towers. Only direct dispatch met the full service targets.

[Experiment and limits](service-methods.md) · [All comparisons](data/service/comparison.csv) · [Every trial](data/service/trials.csv) · [Busy baseline](data/service/saved-busy.csv)
