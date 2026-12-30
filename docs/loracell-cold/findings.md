# LoRaCell 1G cold restart recovery

**Design decision.** Adopt the [protected admission and restart policy](../loracell-onboarding/findings.md) in regional simulation. Treat a lost volatile queue as a real loss of custody. Give the sender the job of recovering a missing DM and the recipient the job of proving delivery. Keep multicast best effort. The recommended extension is `probe_slot_late_catch` in the [cold restart runner](../../tools/loracell_cold/cold.py).

The most useful metric is the fate of messages already pending when power fails. Without recovery, the new traffic alone looks healthy at 99.916% confirmed. In the same runs 1,007 of 3,247 previously pending messages failed to get a receipt in time. The recommended extension reduces that to 81. It recovers **926 more pending confirmations** and closes 98.3% of the gap to keeping the queues intact.

## Eight sites lose power together

The comparison pools 24 paired four-hour runs per policy. All four MR hubs and four busy SR sites restart 135 minutes into the run. A 15-minute failure of backbone link 0–3 starts at the same instant. Another 500 clients apply for IDs. The same 352 residents, 16 small SR extenders, 28 radios, LoRa backbone, local Wi-Fi, RF assumptions and offered traffic are used throughout. There is no Internet path, legacy traffic or added link margin. New applicants contribute control load only.

| Measure | Queues retained | Cold, no new recovery | Cold, recommended |
|---|---:|---:|---:|
| Previously pending DMs confirmed | 3,182/3,247 | 2,240/3,247 | **3,166/3,247** |
| Previously pending, proof within 180 s of restart | 67.75% | 47.98% | 54.20% |
| Pending with a record on an affected queue | 1,420/1,441 | 533/1,441 | **1,397/1,441** |
| Pending with data already delivered | 1,379/1,413 | 931/1,413 | 1,360/1,413 |
| Pending with data still needed | 1,803/1,834 | 1,309/1,834 | 1,806/1,834 |
| Planned DM turns confirmed | 99.752% | 99.717% | 99.746% |
| Planned turns involving a weak client | 99.481% | 99.398% | 99.456% |
| Submitted DMs confirmed | 99.904% | 99.916% | **99.922%** |
| Submitted DMs confirmed before the link returned | 93.441% | 93.610% | 93.441% |
| Regional listeners reached in 60 s | 77.51% | 79.06% | **83.62%** |
| Regional listeners eventually reached | 99.22% | 99.15% | 99.20% |
| Event listeners reached in 60 s | 80.67% | 79.59% | **84.11%** |
| Routine readings received | 98.255% | 98.445% | **98.537%** |
| Critical readings received within 180 s | 1,150/1,152 | 1,151/1,152 | 1,151/1,152 |
| All planned DM turns in the two scored hours | 99.788% | 99.229% | 99.780% |

The regional improvement is 176 extra listener deliveries out of 3,864 chances across 184 posts. Event chat gains 259 out of 5,733. A post has 22 members including the publisher in this workload. The earlier incident event counter included the sender in the denominator. We retain its raw column and exclude the sender here. Regional counts already excluded the sender.

**Recovery is slow for the tail.** Even with retries, only 1,760 pending messages had proof within three minutes. During the first 90 seconds of the incident only 343 of 546 regional listeners received their post within one minute. A restarting cell can be unavailable for 80 seconds. A backlog at the source is the largest measured remaining obstacle. Of 633 missing one-minute listener opportunities, 420 had no timely upload, 110 had an upload but no local transmission by the deadline, and 103 had a local transmission without listener reception. These counts are weighted by audience.

Across the 24 runs, submitted confirmation stayed above 99% in every run, with a 99.604% minimum. One run fell below 99% for planned turns, to 98.896% on seed 61305. Pending recovery reached a low of 92.86% and regional one-minute reach fell to 51.19% in its weakest run. None of those are field guarantees.

## Policy and implementation boundaries

1. **Preserve identity and fence old sessions.** Retain the ID registry, authorized roster, protected secret and replay floors. Keep the 30-day authorization model. Block old data immediately. After a 30 s radio blackout, give residents five ten-second beats of proof and grant service, alarm devices first. Reopen only after a verified proof and decoded grant. Defer new claims for six minutes after radio return, then reserve one in four admission turns for residents. The 95th percentile return was 100 s. Of 6,912 resident returns, 6,911 completed in the observation period. Only 4,063 of 12,000 public claims completed by the 105-minute horizon.
2. **Erase volatile work.** Clear failed-site ordinary and robust downlinks, deferred copies, requests, feedback, receipt caches, repair timers, paging history, spare credit, local Wi-Fi reservations, outgoing C queues and unacknowledged outgoing parcels. Fence outstanding client return appointments through the dark beat. The eight-site trials exposed 9,401 access entries, 439 waiting link records and 793 records inside unconfirmed custody batches across 24 seeds. These include optional copies and overlapping records. Surviving peers retain their transmit queues and link acceptance history. The experiment assumes durable link duplicate and acknowledgment bookkeeping for their prior transfers. It does not repair loss of that history or keys. The simulator retains observations, RF history, airtime accounting and client state.
3. **Replay a missing DM only on demand.** Retain up to 32 outstanding original records per client. Existing receipt inquiries at about 180, 450 and 900 seconds can carry the full original sealed DM. On a proof cache hit, return the saved proof. On a miss, forward the record under a fresh transport sequence while keeping the original logical identity, destination and expiry. Allow two further attempts at roughly 25 and 40 minutes, deferred for up to 12 beats while a client is offline or has other traffic. Leave the normal admission, airtime and queue gates intact. Stop on proof. Transport duplication cannot release an extra application reply.
4. **Require a real recipient proof.** A recipient retains its last 32 generated proofs. A decoded duplicate can return a matching saved proof after two beats. The return goes through an ordinary charged upload, relay path and downlink. Neither a tower ACK nor a missing return generates proof. An upper bound of 64 records at 64 bytes each is 4 KiB per client before indices and security metadata. Actual wire encoding, persistence and RAM use need implementation checks. The radio model assumes the stable logical ID fits the existing record.
5. **Use an idle control opportunity for publishers.** At a site with a grant and no admission work, allow a queued regional or event post at the head of the client FIFO to contend once. Keep all subscriber copies and repair rules. A 64-byte SF10 transmission occupies 209.408 ms. With 30 ms of guard, it consumes 239.408 ms of the otherwise unused 332.288 ms LR grant interval in this MR/SR layout. Multiple simultaneous senders collide. No per-listener receipt or extra wake is required.
6. **Protect delayed sensors in the remaining time.** An awake client with two or more queued readings, no competing work and no primary or fallback assignment may contend with probability one quarter. Two readings fit a 56-byte SF8 transmission of 58.496 ms plus 30 ms guard. Total occupancy with both turns is 327.904 ms, leaving **4.384 ms** beyond those guards. This assumes an existing authenticated grant can indicate availability and that the two added turns have a legal channel assignment. The extension models timing and RF, without allocating or validating the physical hop sequence for these turns. If a new control transmission, additional settling time or LR access is needed, disable this borrowing until the frame is repacked.

Across all four hours, average aggregate tower TX grew by 0.59% and client TX by 1.25% relative to cold. The busiest R2 queue reached 98 of 192 entries. Sensor catch-up attempted 10,429 transmissions across the panel. Of those, 971 collided and 14,610 readings were collected through the extra opportunity. Many would otherwise have arrived later. Net gains were 39 readings in the incident and 586 in the two scored hours. The extra work uses 30 ms guards, the existing 400 ms per-packet limit and 1,800 s site accounting threshold. The compiled controller models queue operations and local Wi-Fi reservations. Packet processing and restart policy are host-side simulation.

## Tradeoffs

- The plain replay and publisher opportunity recovered 96.12% of pending DMs and reached 84.96% of regional listeners within a minute. Two late probes improved pending recovery to 97.57%, with 84.58% one-minute reach and 98.30% routine readings. Sensor catch-up trades roughly one point of regional speed for better routine service in this sample.
- Adding a separate readmission burst on top of late retries, without sensor catch-up, recovered 3,177 pending DMs but reduced routine delivery to 97.81%. With sensor catch-up it recovered just two more DMs than the recommendation, with 98.43% routine service. Leave the readmission burst off.
- A 64-record per-site log of recent access records, replayed for up to three minutes of history, recovered 431 of 551 pending DMs over the first four seeds. Replay from the client with ordinary probes recovered 530 of those 551. The log does not restore erased bridge or backbone records. It represents ideal local persistence with no flash cost.
- In eight matched **hub plus town** restarts, pending recovery rose from 946/1,161 to 1,129/1,161. Regional one-minute reach rose from 80.41% to 88.76%. Submitted DM confirmation was 99.927%, versus 99.931% cold. Routine service rose from 98.49% to 98.63%. All 384 incident alarms arrived in both arms.
- A separate 12-seed **continuous operation** run enabled the recommended logic from startup. It recovered 1,540 of 1,557 pending messages and reached 84.67% of regional listeners within a minute. It delivered 574/576 incident alarms, versus 575/576 in the same seeds of cold operation. Pre-existing work differs in these trials. An extra alarm loss merits more testing.

## Evidence and limitations

The 284 trials used the [onboarding workload](../loracell-onboarding/findings.md) with the same 8,392 planned DMs per scored hour, 7,040 routine readings per hour and 192 alarms per hour. The primary paired trials turn on the candidate behavior at a fixed experiment boundary to preserve the same pending messages across arms. This is a testing switch. Deployed clients can use ordinary timeouts without a network-wide fault announcement. Continuous variants have the suffix `_steady`. The workload is fixed across runs. Individual RF draws can change as different actions consume randomness.

Pending means a submitted DM without a decoded proof at the fault, still within the one-hour deadline from the conversation opener. It includes work at the client. The exposed subset has a DM or its receipt in the affected access queues or outgoing links. The planned denominator includes blocked replies in six-turn conversations opened during the incident. Submitted counts use actual submissions in those 15 minutes. Routine service counts receipt at the sink. One of 192 alarms generated in the preceding three minutes was lost in both cold arms, versus zero lost with retained queues. A cold boot can lose already accepted sensor data. The model has no automatic end-to-end sensor replay.

We resampled 24 paired seeds 2,000 times. The descriptive central 95% interval for the pending gain was +26.47 to +30.68 percentage points. Regional reach gained +1.39 to +7.83 points and event reach gained +1.35 to +7.78. Intervals for submitted confirmation (−0.019 to +0.033) and routine delivery (−0.204 to +0.331) include modest regressions. Alarm counts are too small for a 99.9% guarantee. The initial and additional panels each contain 12 seeds. Variants were explored on this workload, so the additional panel does not constitute independent field validation.

All 32 retained-queue controls reproduced their shared measurements from the earlier study. [Six independent observer runs](audits.json) checked original DM and proof identity, relay chronology, pending receipt scores, multicast listener decodes, routine sink deliveries, alarm arrivals and admission completion. The observer saw 196,894 native DM decodes, 196,373 proof decodes and 165,882 routine sink deliveries. There were no previous-channel conflicts among 116,073 optional proof copies in those runs. The observer shares RF events with the simulator. The [legacy gateway ticket finding](../loracell-simulator-verification.md) remains separate and open. This study excludes legacy traffic. No hardware was operated.

## Reproduction

Use Python 3.11 and a C11 compiler from the LoRaCell root. The default runs three representative traces and five scheduler tests. Audit mode reconstructs the six independent observations. Full mode replays all [batches](batches.json). The last command prints a fresh comparison as CSV.

```sh
python3.11 -B tools/loracell_cold/replay_cold.py
python3.11 -B tools/loracell_cold/replay_cold.py --mode audit
python3.11 -B tools/loracell_cold/replay_cold.py --mode full --jobs 12
python3.11 -B tools/loracell_cold/summarize_cold.py
python3.11 -B tools/loracell_cold/replay_cold.py --mode run --sites pair --policies cold probe_slot_late_catch --stop 4
```

[Trial records](runs.csv) include sent, pending, exposed, group, sensor, queue and admission counts. The [summary](summary.csv) gives pooled rates and worst trials. [Paired comparisons](paired.csv) use only common seeds. The policy tokens `probe`, `slot`, `late`, `catch` and `resume` respectively select DM replay, the extra publisher uplink, the 25/40-minute timers, two-reading catch-up and an additional retry after reauthorization. Exploratory `fast` advances existing copies and `tail` allows weak group publishers on the existing late retry turn.

Jonathan Yantis. Code and documentation under MIT. Original simulation data under CC BY 4.0.
