# Getting regional chat to more listeners within ten seconds

[Run the study](../simulator.md#test-earlier-access-and-feeder-reliability) · [Pooled rates](summary.csv) · [Matched controls](controls.csv) · [Individual trials](runs.csv) · [Simulator source](../../tools/loracell_express.py)

**Both group sizes exceeded 50% on average at light and medium loads.** The strongest result that allowed for correlated losses used an earlier chance to submit a group post, SF9 on the outer uplinks, and a second SF7 copy when a regional post occupied a feeder packet by itself. This is an optional profile for sites with spare airtime. The [simpler two-pass schedule](../loracell-waves/findings.md) is the control for all new comparisons.

## What a listener sees

Values compare `dual` with `sf9-shared`. Each row covers 1,479 posts, 24 matched runs and 48 scored network-hours. “By 10 s” means ten seconds from publication, including time spent waiting to upload. A 24-member group has 23 listeners. The 104-member group has 103. The author is excluded.

| Planned DMs/h | Members | By 10 s | By 60 s | Everyone by 60 s | Runs over 50% by 10 s |
|---:|---:|---:|---:|---:|---:|
| 670 | 24 | 34.39% → 55.16% | 93.12% → 94.96% | 57.88% → 66.40% | 0 → 20 of 24 |
| 670 | 104 | 39.96% → 60.89% | 96.06% → 96.80% | 40.97% → 49.36% | 0 → 23 of 24 |
| 2,771 | 24 | 32.91% → 52.27% | 91.77% → 94.31% | 55.92% → 64.84% | 0 → 17 of 24 |
| 2,771 | 104 | 37.45% → 57.80% | 95.01% → 96.90% | 37.59% → 46.92% | 0 → 20 of 24 |

In the smaller group at medium load, ten-second reach averaged 51.73% on the star, 51.58% on the line and 53.48% on the ring. For routes requiring a source feeder, a backbone hop and a destination feeder, it rose from 32.94% to 53.23%. The larger group's equivalent rose from 33.65% to 55.11%.

There was one reversal in 96 comparisons. On the light line with 24 members and seed 61330, 55 of 67 posts reached the sender's tower within ten seconds, down from 61. Ten-second reception fell from 684 to 600 of 1,541 intended receptions. Sixty-second reception rose from 1,437 to 1,455. Other trials improved but remained below 50%. The worst early result for the candidate was 38.94%.

## Do other services pay for the improvement?

Each schedule below covers the same offered traffic across both group sizes and light and medium loads. Reused traffic seeds are matched observations. DM confirmation requires a recipient receipt back at the sender before the conversation closes, one hour after its opener. Blocked replies count against both schedules.

| Measure | Two passes | Earlier access and SF9 with correlated copies |
|---|---:|---:|
| DMs delivered within 10 s | 65.56% | 66.98% |
| DM receipts within 60 s | 91.74% | 92.32% |
| Confirmed DMs out of 330,300 | 330,179 (99.963%) | 330,197 (99.969%) |
| Confirmed priority DMs out of 36,864 | 36,861 | 36,861 |
| Critical reports by 180 s out of 36,864 | 36,862 | 36,864 |
| Routine readings collected out of 1,597,440 | 1,576,874 | 1,577,143 |
| Routine readings under 180 s | 81.376% | 81.346% |
| Other group receptions out of 313,572 | 312,516 | 312,605 |
| Everyone by 10 s out of 5,916 posts | 1 | 10 |
| Everyone by 60 s | 2,845 | 3,365 |
| Everyone by 180 s | 4,426 | 4,477 |
| Everyone by one hour | 5,742 | 5,725 |
| Tower TX seconds per network-hour | 5,620 | 5,998 |
| Client TX seconds per network-hour | 485.5 | 484.1 |

All 96 light and medium candidate runs cleared 99% confirmation. The lowest was 99.63%. Some cases fell slightly against their controls. For example, medium traffic with 24 members went from 99.973% to 99.960%. The candidate collected 269 more readings overall, but 480 fewer arrived under three minutes. Seventeen fewer posts reached every listener by the hour. The experiment improved early reception and preserved high receipt and sensor delivery in aggregate. It does not establish zero service regressions.

The main cost is **6.7% more tower transmit time**. The outer feeders carry compact ACKs and status traffic as well as data at SF9. Across the network, feeder transmission rose from 654 to 1,029 seconds per hour. The highest rolling board spend rose from 873 to 885 seconds against the modeled 1,800-second limit. These totals add concurrent transmissions on separate radios. They exclude receiver energy.

## Is the extra machinery justified?

| Assumption | Light, 24 | Light, 104 | Medium, 24 | Medium, 104 |
|---|---:|---:|---:|---:|
| Two-pass control | 34.39% | 39.96% | 32.91% | 37.45% |
| SF7 with independent copies | 56.56% | 60.02% | 53.04% | 57.82% |
| SF7 with correlated copies | 48.50% | 55.38% | 46.74% | 52.25% |
| SF9 outer uplinks with independent SF7 copies | 57.22% | 63.59% | 56.72% | 60.22% |
| SF9 outer uplinks with correlated SF7 copies | 55.16% | 60.89% | 52.27% | 57.80% |

The lighter SF7 approach adds about 0.4% to network tower TX. It is attractive where successive hops experience independent losses. If losses are correlated, SF9 on the outer uplinks earns its airtime when both group sizes matter. Keep the ordinary two-pass profile available under pressure.

### Separate access from forwarding

These checks use the original four seeds only. Each percentage is listener reach by ten seconds for 741 posts. `layout` holds the new openings empty and uses the old Wi-Fi lead. `access` and `forward` each change one part of that layout. `both` combines them. The first group of results uses the existing SF7 feeder link model.

| Calendar | Light, 24 | Light, 104 | Medium, 24 | Medium, 104 |
|---|---:|---:|---:|---:|
| `dual` | 33.37% | 39.07% | 31.79% | 36.40% |
| `stage` moves the local Wi-Fi cutoff only | 34.58% | 40.83% | 32.78% | 39.87% |
| `layout` reserves room only | 33.00% | 38.99% | 32.11% | 38.19% |
| `access` opens the sender positions | 39.89% | 46.94% | 37.47% | 43.35% |
| `forward` stages later and repeats eligible feeder packets | 46.68% | 52.19% | 42.76% | 47.19% |
| `both` combines access and forwarding | 54.83% | 56.75% | 50.11% | 55.40% |
| `sf9-single` uses robust outer uplinks without repeats | 47.27% | 57.79% | 47.58% | 54.07% |
| `sf9-shared` includes correlated SF7 copies | 52.84% | 58.32% | 50.32% | 56.44% |
| `sf9-flat` removes the assumed SF9 reception benefit | 44.27% | 50.02% | 41.25% | 48.46% |

**The RF assumption matters.** The existing [feeder model](../../tools/loracell_tiers.py) assigns 15%, 20%, 25% and 35% packet loss to the four outer rows at SF7, falling to 6%, 7%, 8% and 10% at SF9. The two weakest rows still suffer complete one-minute outages every 30 minutes. Keeping SF9 airtime but using the SF7 losses cuts medium ten-second reach to 41.25% and 48.46%. These are sensitivity cases, not measured bounds. Link placement, fading and interference could change the result.

### Busy networks

The following four-seed runs keep the regional posting rate fixed. Additional load comes from DMs. The candidate is `sf9-shared`. All 12 busy trials per size returned at least 99% of DM receipts. At overload, just 9 of 12 passed per size in each arm.

| Planned DMs/h | Members | By 10 s | By 60 s | DM confirmation | Routine collection |
|---:|---:|---:|---:|---:|---:|
| 5,630 | 24 | 29.57% → 45.40% | 89.54% → 93.04% | 99.784% → 99.776% | 98.68% → 98.63% |
| 5,630 | 104 | 34.00% → 52.59% | 92.88% → 96.44% | 99.806% → 99.797% | 98.67% → 98.63% |
| 8,439 | 24 | 27.84% → 41.76% | 86.62% → 90.42% | 99.113% → 99.163% | 98.43% → 98.43% |
| 8,439 | 104 | 30.24% → 46.33% | 90.33% → 93.71% | 99.189% → 99.135% | 98.36% → 98.40% |

## What changed on the air

1. **Source access.** Reserve a short open position before each outer collection. Only a ready regional post at the front of a client's queue can contend. Existing grant, backoff, primary and fallback rules apply. Simultaneous attempts collide. Busy towns get a position where the calendar fits. Hubs use an available SF9 gap near collection. The control and sensor appointments remain booked.
2. **Backbone forwarding.** Stage data for the second radio over local Wi-Fi 15 ms before its turn instead of 40 ms. The existing serialized 3 ms transfers, loss probability and three-attempt limit remain. A late packet waits. The RF guard stays at 30 ms.
3. **Feeder copies.** Two 72-byte SF7 frames with guards fit a 140 ms reservation. Only a standalone regional packet qualifies. Both transmissions cost airtime even if the first works. They use one custody sequence and are delivered once at the end of the reservation. A mixed batch retains one transmission. No member receipts are added.
4. **Optional SF9 uplinks.** Alternate halves of the 16 outer sites. While one half submits and collects, the other uses its existing pair of downlinks. The outer site's uplink to its hub accommodates 104 bytes including the 24-byte envelope and the largest single forwarded critical report. The SF9 backbone carries up to 168 bytes per turn. Extra queued objects keep their order. Busy-town feeders and all feeder downlinks still use SF7.

The independent model gives the second copy another loss draw. The correlated model (`shared`, `sf9-shared`, `sf9-flat`) reuses the first outcome half the time and draws independently otherwise. The schedule never inspects that outcome to decide whether to send. Separate radio loss streams can diverge once a schedule changes. There is no additional received-power allowance. Physical channel separation, co-site isolation, listening power and installed radio behavior remain unverified.

## Reproduce the results

The [driver](../../tools/loracell_express.py) runs the 24-site Python model with 416 clients, 28 radios, four dual-radio hubs, star, line and ring backbones, and local Wi-Fi only. Keep the two bounded spare broadcasts from the [regional group study](../loracell-groups/findings.md). The rate is about 30 regional posts/h, plus local groups, weather, 8,320 routine readings and 192 critical reports/h. Score posts and planned DM turns in the middle two hours of each four-hour run. Count transmit time for the whole run. Matched seeds reuse the workload across calendars, member counts and DM loads. Listener observations and repeat uses of a seed are correlated.

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/express.XXXXXXXX)
python3.11 -B tools/simulate.py express "$out/main.csv" --summary "$out/main-rates.csv" \
  --graphs star line ring --loads eighth half --modes both shared sf9 sf9-shared \
  --seeds 61305 61319 61330 61342 61343 61353 61356 61359 --workers 8
python3.11 -B tools/simulate.py express "$out/check.csv" --summary "$out/check-rates.csv" \
  --graphs star line ring --loads eighth half --modes stage layout access forward sf9-single sf9-flat \
  --seeds 61305 61319 61330 61342 --workers 8
python3.11 -B tools/simulate.py express "$out/stress.csv" --summary "$out/stress-rates.csv" \
  --graphs star line ring --loads event plus --modes both sf9-shared \
  --seeds 61305 61319 61330 61342 --workers 8
~~~

Each command includes a matched `dual` run automatically. The saved study counts the 48 overlapping light and medium controls only once. [Runs](runs.csv) contains 912 unique trials. [Summary](summary.csv) pools counts for each calendar and workload. [Controls](controls.csv) uses only the first four seeds at light and medium loads for comparison across all variants. All 144 two-pass baselines matched the common columns of the earlier trial ledgers. A 60-run replay checked the integrated command against the experiment counters. No replay contributes extra observations.

The study is a scheduling simulation. It does not qualify a controller, validate field loss assumptions or change the published comparison. See [model limitations](../loracell-simulator-verification.md).

© 2026 Jonathan Yantis. Text and code MIT. Original simulation datasets CC BY 4.0.
