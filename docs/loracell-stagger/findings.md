# Cold towers and pending DMs

**Keep the protected restart. For a coordinated restart, offer one reserved retry after the device proves its identity and decodes a fresh grant.** This is a candidate for testing. It improves recovery, but the three-minute 99% target is out of reach in the simulated outage. Keep the ordinary policy for isolated failures while the two-site result remains uncertain.

## The clock starts at power loss

All four hubs and four towns lose their volatile queues at once. A backbone link fails for 15 minutes and 500 applicants arrive. Each policy sees the same 3,247 submitted DMs without receipts at the fault across 24 trials. The conversation deadline stays fixed at one hour from the opening DM. The timer never resets on a retry.

| Retry policy | Proof by 180 s | By 300 s | By close | New submissions delivered in 10 s during first 180 s | Incident planned DMs confirmed | Routine readings | Critical reports | Regional listeners in 60 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Protected restart | 1,760 (54.20%) | 80.29% | 97.51% | 2,836 / 9,117 | 99.746% | 98.54% | 1,151 / 1,152 | 83.62% |
| One query 0–20 s after release | 1,880 (57.90%) | 80.97% | 97.72% | 2,758 / 9,161 | 99.747% | 98.51% | 1,151 / 1,152 | 84.81% |
| One reserved retry | 2,162 (66.58%) | 85.00% | **98.71%** | 2,831 / 9,589 | 99.741% | 98.50% | 1,151 / 1,152 | 85.09% |
| Reserved plus query if unpolled | **2,198 (67.69%)** | 86.48% | 98.28% | 2,765 / 9,514 | 99.744% | 98.46% | 1,151 / 1,152 | 84.50% |
| Up to two reserved plus query | 2,161 (66.55%) | 85.96% | 98.34% | 2,814 / 9,517 | 99.720% | 98.37% | 1,152 / 1,152 | 82.53% |

One reserved retry gained 402 confirmations by 180 s. The paired estimate is +12.38 percentage points (95% whole-run bootstrap interval +10.45 to +14.22). Of the 1,085 still pending at that deadline, 515 lacked a recipient delivery and 570 lacked a returned proof despite delivery. For 170, the sender or a still-needed recipient had no usable normal release by the deadline. Keeping those simulated releases and the access fence would cap confirmation at 94.76% even with perfect subsequent delivery. That bound is specific to these trajectories. Weak-endpoint recovery went from 47.68% to 55.11%.

Even starting a different clock at each restarted sender’s normal release gives 2,397 / 2,872 (83.46%) in the next three minutes. This excludes senders outside the restart, and counts no return as failure. The 99% service target needs 3,215 / 3,247 on the fault clock. Even keeping all queues in the [retained-queue control](../loracell-cold/findings.md) achieved only 67.75% on that clock.

## Normal service and smaller failures

- More replies become possible when pending DMs arrive. In the first three minutes, the single reserved retry admits 472 more submissions. Five fewer arrive within ten seconds. The fraction drops from 31.11% to 29.52% (paired difference −1.58 points, interval −2.22 to −0.84). These submissions are an outcome-dependent population. For the same 12,222 planned turns in conversations opened then, 12,193 received proof by close versus 12,195 in the control.
- Over the full incident, 62,400 of 62,562 planned turns confirmed. Ten-second delivery for that fixed cohort rose from 43.24% to 43.57%. The paired change in incident confirmation was −0.005 points (−0.093 to +0.062), routine delivery −0.038 (−0.189 to +0.107) and regional 60-second reach +1.48 (−1.32 to +4.24). These results do not establish zero harm. One of 192 critical reports generated immediately before the incident was lost in both policies. No sensor endpoint retry was added.
- In eight two-site restarts, three-minute proof rose from 780 to 802 of 1,161 (+1.89 points, interval −1.12 to +5.08). Weak-pair performance fell from 60.29% to 56.86%. All 384 incident alarms arrived in both. Do not assume the eight-site gain for a single failing tower.
- The two- and three-wave bursts, proactive proof replay and queue bypass have only three pilot runs each. Two alternate poll formats have four. They are retained in the raw results, excluded from the main comparison and never pooled into other policies.

## How to spend spare time

Reuse [protected admission](../loracell-onboarding/findings.md) and [client-held recovery](../loracell-cold/findings.md). Power is off for 30 seconds. The next five ten-second beats are for returning devices. A device includes a bounded count with its proof, 25 bytes instead of 24 at the same modeled SF9 airtime. Mandatory proofs get the first part of the 1.60–3.84 s uplink window. A fixed roster order spends only residual space on previously granted devices. The device must decode its fresh grant and the poll. A missed poll costs the slot. General downlink service stays fenced until at least 80 seconds. A full SF10 upload uses 239.408 ms including 30 ms guard. The single-retry arm used 1,724 attempts, 1,548 received, and 361.02 seconds of extra handset transmission across 24 runs and eight sites. This assumes the roster index fits the signed control map. It needs wire-format verification.

The device offers the oldest eligible record. A missing cache entry can cause a new transmission of the same message. Only an actual recipient proof counts. Unreserved queries wait for an empty source queue for up to two further beats. The [simulator](../../tools/loracell_stagger/stagger.py) changes only incident recovery. Both branches have identical pre-fault state. The 24-site LoRa ring serves 352 residents through 28 radios with local Wi-Fi, the compiled R2 queue controller, 192 entries and 6/5 Wi-Fi sizing. No Internet path, extra RF margin or hardware results are assumed. Authentication models checks, airtime and admission state. It does not run a cryptographic handshake.

## Reproduction

Run from the repository root with Python 3.11 and a C11 compiler.

```sh
python3.11 -B tools/loracell_stagger/replay_stagger.py
python3.11 -B tools/loracell_stagger/replay_stagger.py --mode audit
python3.11 -B tools/loracell_stagger/replay_stagger.py --mode full --jobs 12
python3.11 -B tools/loracell_stagger/summarize_stagger.py
```

The [180 runs](runs.csv) include 32 baseline replays that match every common field of the protected controls. The [six witnesses](audits.json) reconstruct proof times from recipient and sender events and check sensor sinks, distinct listeners and radio allocations. They share the simulated RF model. The [summary](summary.csv) pools counts and the [paired intervals](paired.csv) resample whole runs 2,000 times. They describe seed variation, not field confidence or proof of equivalence. The [batch list](batches.json) gives exact pilot and comparison ranges.

Copyright © 2026 Jonathan Yantis. Code and documentation MIT. Original simulation data CC BY 4.0.
