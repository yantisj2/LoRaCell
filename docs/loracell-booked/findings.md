# Prearranged SF7 and SF9 feeder turns

[Run the comparison](../simulator.md#book-feeder-formats-before-transmission) · [Results](runs-summary.csv) · [Additional seeds](additional-summary.csv) · [Source](../../tools/loracell_booked.py)

**Carry selective SF9 forward with the original feeder timings and paced link ACKs for the first HTV4 trial.** Both endpoints select a single format before the appointment. No receiver must identify a preamble and change formats inside the slot. This policy (`paced`) kept average ten-second listener reach above 51% for both group sizes at light and medium load. It returned 330,185 of 330,300 DM receipts and collected all 36,864 critical reports within three minutes in the main trials.

For networks that need more TX headroom, `wide` books a short SF7 status window followed by a separate payload window. It saved **28 more tower TX seconds per network-hour** than `paced` and left less margin on the smaller group's medium workload. It also requires shifting some appointments. Keep it as an option until field testing can establish the value of that trade.

## Ten seconds from publication

Light traffic averages 670 planned DMs/h and medium traffic about 2,771. Group sizes include the author. The four reach columns give the share of intended listener deliveries completed in ten seconds. Tower TX sums simultaneous transmissions across 28 radios. The last two columns compare the middle two hours of each run to the original two passes (`dual`) and the cost of blanket SF9 (`sf9-shared`). The previous `data24` reference assumes perfect preamble decisions.

| Mode | Light 24 | Light 104 | Medium 24 | Medium 104 | TX s/h | Above dual | Extra TX saved |
|---|---:|---:|---:|---:|---:|---:|---:|
| `dual` | 34.39% | 39.96% | 32.91% | 37.45% | 5,621.1 | 0.00% | — |
| `data24` | 53.01% | 59.23% | 52.09% | 58.20% | 5,748.5 | 2.27% | 66.4% |
| `sf9-shared` | 55.16% | 60.89% | 52.27% | 57.80% | 6,000.6 | 6.75% | 0.0% |
| `link24` | 53.42% | 59.07% | 51.40% | 56.96% | 5,856.3 | 4.18% | 38.0% |
| `bare` | 48.63% | 55.41% | 47.56% | 52.36% | 5,657.0 | 0.64% | 90.5% |
| `fixed` | 51.74% | 57.52% | 47.37% | 52.60% | 5,733.5 | 2.00% | 70.4% |
| `book` | 50.75% | 56.82% | 47.78% | 53.85% | 5,733.9 | 2.01% | 70.3% |
| `halfbook` | 48.56% | 56.88% | 47.96% | 53.95% | 5,721.7 | 1.79% | 73.5% |
| `lease` | 52.44% | 57.15% | 48.03% | 55.72% | 5,763.8 | 2.54% | 62.4% |
| `renew` | 52.91% | 59.03% | 48.58% | 56.18% | 5,764.3 | 2.55% | 62.3% |
| `wide` | 52.28% | 57.59% | 50.76% | 56.86% | 5,769.5 | 2.64% | 60.9% |
| `paced` | 53.09% | 60.18% | 51.26% | 56.03% | 5,797.6 | 3.14% | 53.5% |

The [prior whole-link reference](../loracell-adapt/summary.csv) (`link24`) spent 131.5 seconds/h on empty SF9 status. Pacing the last two repeats cut that to 72.0. Across the full four hours including startup, the original 6.71% premium fell to **2.55% with paced ACKs** and **2.19% with wide appointments**. These recover 62.1% and 67.4% of the original increment respectively. The table uses steady operation because all selective links start out on cheaper SF7.

### Consistency and other services

With 24 members at medium load, `paced` exceeded 50% in 17 of 24 runs. `wide` did so in 15. Eight additional traffic seeds at the same load gave **54.64%** for `paced` (23 of 24 runs above 50%) and **51.52%** for `wide` (13 of 24). These are pooled averages. Neither calendar guarantees ten-second delivery. For 104 members at medium load, `paced` reached 97.02% of individual listeners by 60 seconds and reached everyone on 47.40% of posts.

Each row below counts all planned turns, including blocked replies. A DM counts as confirmed only when the recipient's receipt reaches the sender within one hour of the conversation opener. The main workloads include 1,597,440 routine readings, 36,864 critical reports and 5,916 regional posts. Fresh routine readings arrive in under three minutes. Critical reports have a 180-second deadline.

| Mode | Confirmed DMs | Confirmation | Receipt by 60 s | Routine collected | Fresh | Critical on time | Posts reaching everyone by 60 s |
|---|---:|---:|---:|---:|---:|---:|---:|
| `data24` | 330,186 | 99.965% | 91.914% | 98.735% | 81.392% | 36,864 | 3,378 |
| `sf9-shared` | 330,197 | 99.969% | 92.316% | 98.729% | 81.346% | 36,864 | 3,365 |
| `wide` | 330,183 | 99.965% | 92.057% | 98.726% | 81.361% | 36,862 | 3,346 |
| `paced` | 330,185 | 99.965% | 92.045% | 98.746% | 81.409% | 36,864 | 3,424 |

All 96 main runs of each finalist cleared 99% DM confirmation. The lowest `paced` result was 99.40% and the busiest board used 894 seconds in a rolling hour. Against `data24`, `paced` returned one fewer DM receipt and delivered 80 fewer nonregional group receptions out of 313,572. It collected 174 more routine readings and reached everyone on 46 more regional posts by one minute, but seven fewer by one hour.

### Losing the schedule update

For the 24-member medium case, we suppressed the promotion bit throughout the first minute of each hour, leaving the rest of the frames and normal RF losses in place. This isolates disagreement over the schedule. It does not simulate a full tower outage. Each row covers 9,216 critical reports. The last column counts attempted transmissions with the hub listening on the wrong SF across the whole network.

| Mode | By 10 s | DM confirmation | Critical on time | Mismatches/h |
|---|---:|---:|---:|---:|
| `lease` | 48.03% | 99.970% | 9,216 | 19.7 |
| `lost` | 48.72% | 99.980% | 9,215 | 61.1 |
| `wide` | 50.76% | 99.971% | 9,215 | 2.9 |
| `wide-loss` | 49.79% | 99.968% | 9,211 | 71.3 |
| `paced` | 51.26% | 99.967% | 9,216 | 3.6 |
| `paced-loss` | 50.83% | 99.971% | 9,210 | 90.8 |

The missed updates cost six timely critical reports with `paced`. This failure mode belongs in the HTV4 tests. Log the selected SF at both ends, which hourly request each hub decoded, the delay to their next common SF7 turn, and the age of the oldest unacknowledged packet. Verify the 30 ms guard and the protected schedule bit on the target before treating either profile as ready for field use.

## What changed in the simulator

The adopted starting point is [selective SF9 for payloads](../loracell-adapt/findings.md), labelled `data24`. Only the 16 outer feeder uplinks can change. Every hour, each sender checks first-attempt SF7 sequences still awaiting an ACK after two reverse opportunities. With at least 24 samples it requests SF9 at 24% missing and drops back below 18%. With fewer samples it holds the decision and keeps collecting evidence. The sender cannot distinguish a lost payload from a lost ACK. No decision reads the simulated loss probability.

### Separate status and data appointments

The two groups of outer sites open their existing regional submission windows concurrently. Each group then takes a 263.072 ms feeder turn while the other uses its pair of client downlinks. This adds 51.568 ms to each of the two collection passes. In three of the four beat shapes, one late busy-town downlink moves to an earlier idle interval. Validation checks radio overlap, appointment counts, the 30 ms guards and the 9.7 s cutoff throughout the 18-beat cycle. Queue eligibility freezes at the start of the block. Receivers release packets at the common end-of-block cutoff, even for early arrivals.

| Mode | First appointment | Second appointment |
|---|---|---|
| `wide`, `renew`, `lease` | 60.784 ms at SF7 for a 52-byte status | 202.288 ms for a payload up to 104 bytes at the previously agreed SF |
| `fixed` | 83.824 ms at SF7 for status or payload up to 104 bytes | 179.248 ms at SF9 for a qualifying payload up to 88 bytes |
| `book`, `halfbook` | Same split as `fixed` on eligible turns | A full SF7 payload turn replaces the split every fourth or second turn respectively |
| `bare` | Same status appointment as `wide` | SF7 payload on every turn |

The sender uses at most one appointment in a block. All intervals include guards. An isolated SF7 regional packet can still use its bounded second copy in the full payload appointment. The shorter split cannot fit that copy. On a split turn, oversized data stays at SF7. The `fixed` variant lets regional packets use any qualifying SF9 appointment and keeps ordinary traffic at SF7 every fourth turn. Receivers can run the entire fixed pattern even without an updated loss estimate.

**The hourly agreement.** A promoted sender repeats one bit assumed available in its protected envelope at the first opportunity of each minute. This common SF7 turn can carry data or a charged status frame. Each hub resets to SF7 on the hour. A decoded request changes subsequent appointments. A missing request can cause a disagreement, which costs the full transmission and ordinary retry. `lease` and `renew` keep every fourth payload appointment at SF7. `wide` keeps one of twelve at SF7 to collect evidence. `renew` and `wide` also repeat the bit in empty SF7 status packets already going out. Even when the first appointment is silent the next radio format follows the timetable. There is no same-slot preamble decision.

**Keeping the old timing.** `paced` retains the [original whole-link schedule](../loracell-adapt/findings.md) with one 202.288 ms appointment per pass, SF7 on the first uplink of each minute and the first uplinks of beats 2–4 each hour. A promoted link uses SF9 on the remaining turns. The first two return reports after new data are immediate. Standalone third and fourth copies can wait for data, SF7 or a heartbeat. A new report restarts the count. This changes the timing of duplicate link ACKs only. User receipts are still required.

## Evidence and scope

Each primary workload uses 24 sites with 28 radios, four dual-radio hubs, local Wi-Fi and LoRa between sites. Eight matched traffic seeds run on each of a star, line and ring. The 416 clients also generate 8,320 routine and 192 critical sensor reports per hour, local groups and weather. Per group and load there are 1,479 regional posts in 48 scored network-hours. Group size includes the sender. The ten-second metric counts individual listeners from publication, including source wait. Workloads reuse seeds and listener outcomes are correlated.

The middle two hours of each four-hour run measure service and steady transmit cost. The first hour gathers observations and the final hour drains queues. Extra TX saved is (blanket SF9 − candidate) / (blanket SF9 − original two-pass) using summed tower transmit seconds. Idle reservations and receiver power are separate from transmitted airtime. The upper bound remains 1,800 seconds per board in a rolling hour. Recovered TX budget does not create extra TDMA slots.

RF loss and correlated SF7 copies follow the [prior study](../loracell-adapt/findings.md#receiver-sensitivity). This Python experiment assumes synchronized towers and the existing channel plan. It checks each board's schedule. It does not establish RF isolation between simultaneous sites, the measured SF9 advantage, actual retune time, or controller and firmware readiness. See [verification scope](../loracell-simulator-verification.md).

## Reproduce

Run with Python 3.11 and assertions enabled. The [driver](../../tools/loracell_booked.py) checks matched traces and appointment counters. Use `--refresh` to regenerate saved references. These commands produce fresh files with repeated references counted once in the combined study.

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/booked.XXXXXXXX)
run_booked_feeders() {
  name=$1
  shift
  python3.11 -B tools/simulate.py booked "$out/$name.csv" --summary "$out/$name-summary.csv" \
    --graphs star line ring --workers 8 --seeds 61305 61319 61330 61342 61343 61353 61356 61359 "$@"
}
run_booked_feeders main --loads eighth half --modes bare fixed halfbook book lease renew wide paced
run_booked_feeders loss --loads half --members 24 --modes lost wide-loss paced-loss
python3.11 -B tools/simulate.py booked "$out/check.csv" --summary "$out/check-summary.csv" \
  --graphs star line ring --workers 8 --seeds 61401 61402 61403 61404 61405 61406 61407 61408 \
  --members 24 --loads half --modes wide renew paced
~~~

[Primary runs](runs.csv) and [rates](runs-summary.csv) cover 840 new trials and 384 matched references. [Additional runs](additional.csv) and [rates](additional-summary.csv) cover 72 new trials and 96 references. Deduplicate on mode, graph, seed, member count and load. A separate fresh replay of all 15 profiles on the medium 24-member ring with seed 61305 matched the saved rows column for column and contributes no additional trials. The references come from the two [selective feeder ledgers](../loracell-adapt/findings.md#reproduce). [Regression tests](../../tools/test_loracell_booked.py) cover timing, lost announcements and ACK deferral.

© 2026 Jonathan Yantis. Text and code MIT. Original simulation datasets CC BY 4.0.
