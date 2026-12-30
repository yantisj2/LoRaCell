# Using the QK tower transmit budget

Offline simulation · Jonathan Yantis · MIT

The [follow-up guard study](qk-guards.md) traces the 90 ms allowance and tests tighter data slots under synthetic BLE load.

**Keep the 90 ms turnaround allowance for the first comparison.** Use stronger signed grants, two sealed messages per SR downlink when queued, and a small number of longer uplinks for weak talkers. The `trimShield` plan gives a busy venue nine express positions while retaining all sensor primaries. Where backhaul needs its full parcel size, use `reach` for coverage or `medium` for a crowded venue. Test the faster `shield60` frame separately. Its 60 ms turnaround has no hardware qualification.

All 96 final runs used **zero extra dB** at both ends, including the receiver. They cover 624 simulated network-hours. No target, PPS source or radio was operated. The [previous study](qk-beats.md) describes the 24 towers, independent local PPS, 36 LoRa radios, MR/IP core, BLE extensions, 1,728 clients, security envelope and traffic. The received-power distribution and SF-dependent decode thresholds are synthetic. A higher spreading factor buys modeled sensitivity with extra airtime. There is no change to the power, distance, obstruction or QK profile.

## What fits

The earlier 349 s/h figure was a maximum rolling **site** charge in a dense, improved-coverage scenario. In the new zero-gain dense baseline it was 362 s/h at an LR site and 101 s/h at the venue. The 1,800 s/h allowance counts both site transmitters. Client uplinks, listening, BLE, QK transmission and turnaround consume time outside that ledger. They cannot simply be replaced with tower TX. The old serialized schedule ends at +9.576592 s on a ten-second beat. The earliest next QK launch is +9.8 s.

Even completely filled, the baseline can charge at most 517.86 s/h at the busiest site and 136.42 s/h at SR. The largest upper bounds for the evaluated layouts are 644.56 s/h at LR and 301.08 s/h at SR. The [calculation](../tools/qk_spend.py) counts 361 beats, with maximum data and relay payloads, full management batches, and the displaced SR transmission on management beats. These are upper bounds under the scheduled roles, not estimates of legal duty cycle.

Three ordinary downlink turns per branch remained empty after moving the final SR, MR and LR downlink to the fallback position. Reclaiming these turns saves 490 ms per beat. Resizing slots to their largest actual packet adds further space. Preserve the [hop constraint](qk-regions.md#dwell-and-rf-accounting), nine non-QK site TX positions, serial branch operation, 90 ms grant guards and two upstream turns per backhaul link. All new layouts finish by +9.7 s. The longest burst is 369.152 ms. The minimum possible channel reuse gap exceeds ten seconds. The simulated channel assignment and maximum on-air times still need hardware and regulatory verification.

## Dense sensor traffic with chat

Two 24-hour runs per plan offered 1,658,880 readings, including 342,720 from originally weak clients. There were 782,265 intended regional listener deliveries. Define weak by the original minimum of the uplink and SF7 timing margins falling below 6 dB. The cohort does not change after reassignment. The four-person venue surges, regional posts and routed traffic remain active. Peak TX columns show seconds per rolling hour. Keep the chat-first policy and four-value sensor buffer.

| Plan | Peak site | Peak venue | Weak regional | Weak private | Weak sensor | Readings at IP per hour | Complete listener-hours |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 362 | 101 | 93.98% | 92.58% | 90.41% | 33,819 | 93.41% |
| Full relay, stronger access, 90 ms | 418 | 189 | 96.24% | 94.75% | 92.42% | 33,967 | 96.47% |
| Smaller relay packets, 90 ms | 418 | 189 | 96.13% | 94.74% | 92.30% | 33,957 | 96.41% |
| Smaller relay packets and protected talkers, 90 ms | 412 | 181 | 96.05% | 94.64% | 93.00% | 34,009 | 96.42% |
| Fourteen express positions, 60 ms | 441 | 189 | 96.52% | 94.73% | 92.60% | 33,980 | 96.46% |
| Twelve positions and protected talkers, 60 ms | 457 | 197 | 96.71% | 94.94% | 93.12% | 34,015 | 98.71% |

The 60 ms protected variant delivered 1,632,717 readings, up from 1,623,296. Its weak clients still lost 23,581 readings. The share reaching IP before 180 s across all clients increased from 78.75% to 79.95%. Regional delivery rose from 98.71% to 99.35%, with all 43,560 destination-cell copies arriving. A complete listener-hour requires all posts to arrive within their lifetimes. It does not imply delivery within one minute.

The stronger grants account for 91.91 s of mean hourly tower TX, up from 44.57 s. The average site charge increased from 134.01 to 188.43 s/h in the 60 ms protected case. Client transmissions increased from 56.00 to 64.64 RF seconds per cell-hour. Radio listening energy, battery cost and adjacent-area interference remain open measurements.

## Busy venue and late delivery

Each policy saw 9,598 private offers originating at the venue across four independent four-hour runs. The combined surge ran from hours 18–20, with one hour on either side. Offer 1,200 private messages/h at the venue during that surge. The two workloads differ only in selecting four repeat speakers or distributing offers across the original 128 seats. Some destinations move to another cell at admission. Percentages within 60 s include failures. The p95 range is the minimum and maximum across seeds for successful first delivery, in seconds.

| Plan | Four speakers within 60 s | Four speakers p95 | Spread within 60 s | Spread p95 |
|---|---:|---:|---:|---:|
| Baseline | 78.3% | 81–1,457 | 50.7% | 287–574 |
| More SF5 entries, 90 ms | 83.1% | 53–1,012 | 82.4% | 115–381 |
| Intermediate access, 90 ms | 88.8% | 41–728 | 78.3% | 123–200 |
| Full relay, stronger access, 90 ms | 91.2% | 45–686 | 60.5% | 186–295 |
| Smaller relay packets, 90 ms | 91.9% | 38–669 | 74.4% | 142–181 |
| Smaller relay packets and protected talkers, 90 ms | 93.2% | 37–537 | 74.4% | 144–225 |
| Fourteen express positions, 60 ms | 92.3% | 41–565 | 86.8% | 90–130 |
| Twelve positions and protected talkers, 60 ms | 95.0% | 34–414 | 84.9% | 88–135 |

In the four-speaker run, seed 1711 placed two of those clients at about 0.8 and 1.3 dB estimated margin. The 60 ms protected variant delivered 9,581/9,598 venue messages, compared with 9,169/9,598 for the baseline. Yet this difficult seed still had a 414 s p95. For the spread case, the fourteen-position variant reduced collision attempts across the network from 37,217 to 15,940. No tested policy consistently met a one-minute tail target.

The regional result also depends on who originates a post. In the four-speaker stress trials the fourteen-position variant achieved 97.70% complete regional listener-hours versus 89.93% with protected talkers. In the dense trials the order reversed. Keep missing originating uploads visible. With only a few seeds a small number of whole-region misses can dominate complete-hour comparisons.

### How to spend the additional turns

- All alternative layouts pack two independently sealed 40 B objects, a 24 B link envelope and four selector bytes into a 108 B SR downlink when two jobs are ready. Charge one RF attempt. A receiver missing that packet loses both objects. SR grants grow to 160 B for larger selector history. MR and LR retain 128 B. With the exception of the SF5 crowd control, the tested alternatives use SF9/9/10 signed grants at SR/MR/LR. Timing remains on its original schedule. A client missing timing or the current grant cannot send.
- The `crowd` plan doubles SR access to 14 SF5 positions. The `medium` plan has 10 SF6 positions. The `reach` plan gives seven positions and uses SF7/8/9 for express and ordinary downlink traffic. `trim` uses the same PHY choices with nine SR positions. `short60` uses SF7/9/10 and 14 SR positions. At most six SR positions are leased, leaving the rest for new senders. The primary profiles stay at SF5/7/9.
- In `trimShield`, three of nine SR express positions are SF8, with six SF6 positions. In `shield60`, four of twelve are SF8, with eight SF7 positions. The latter uses SF8/10 for MR/LR express and ordinary downlink traffic. Prioritize marginal leases in the longer positions and retain weak leases through short silences. Prefer available long positions after repeated failures. Permit three sealed objects plus a gap mask in a 152 B protected upload. Use SF8 on SR fallback and keep group gap discovery open for up to 120 beats instead of 32. The controller changes multiple features together. It still requires the receiver to decode control. A longer discovery window requires adequate local sequence and cache retention.
- Both trimmed profiles reserve 216 B then 144 B upstream, with 120 B downstream instead of 216 B in every turn. This reduces downstream capacity from four to two 48 B records per turn and the second upstream turn from eight to five 24 B readings. Keep the 400 B/s BLE model and full staging allowance. Neither trimmed dense run set overflowed a relay queue, but 72 and 48 destination-cell copies respectively were missing at cutoff. Keep full relay capacity where transit demand can be higher. A route carrying more than two downstream records every ten seconds cannot sustain the trimmed plan even with perfect reception.
- The 60 ms layouts shorten data and relay turnaround allowances. They preserve the grant and management margins. Treat simultaneous BLE activity, RF switching, authentication, interrupt delays and processing latency as qualification work. All placements and capacity changes are fixed per run. Local leases and lending adapt within each frame. Switching whole profiles in response to changing demand has not been tested.

### Repetition costs

On the four-speaker workload, a third proactive regional broadcast on `short60` increased regional object transmissions from 61,603 to 79,520. Weak regional reception moved from 96.10% to 96.09%. A second private copy for destinations with estimated margin below 6 dB increased weak private reception from 95.31% to 95.49% but worsened the slowest venue p95 from 565 to 839 s. Keep two planned regional broadcasts and request-driven repairs. No scenario requests positive multicast receipts or private proof of delivery.

## Reproduction and scope

The [sweep driver](../tools/qk_spend.py) uses the [serialized layouts](../tools/qk_airplan.py) and the [beat simulator](../tools/qk_beats.py). The new paired mode advances the same slow-fade sequence for each client through silent periods. Fast variation, errors and contention can diverge as policies make different decisions. A stress run exposed duplicate feedback entries after a same-beat repair. The final sweeps, including baselines, use one live feedback entry per delivery and enforce the retry limit at dispatch and on stale entries. Do not directly subtract earlier runs with another error process or different link margin.

Use seeds 1710, 1711, 83171 and 83172 for venue comparisons, and 1710 and 83171 for the dense 24-hour runs. The results are simulated sensitivities with a small number of independent populations. Larger SF choices use the existing nominal 3 dB threshold step. The actual gain, packet-size error curves, SF6 compatibility, fast retuning and interference require field evidence. No additional receiver, antenna advantage, timing holdover, new credential or automatic roaming is assumed.

```sh
python3 -B tools/qk_spend.py hot --cases base reach trimShield shield60 --seeds 1711
python3 -B tools/qk_spend.py all --save artifacts/local/qk-spend-new > /tmp/qk-spend.csv
python3 -B tools/qk_spend.py all --read artifacts/local/qk-spend-new --individual
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
```

Use a new directory for each saved suite. The CSV includes the raw denominators, per-case peak TX, weak-client and sensor outcomes. Original simulation results and derived CSV datasets are CC BY 4.0, Jonathan Yantis.
