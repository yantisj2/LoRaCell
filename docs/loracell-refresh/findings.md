# LoRaCell 2G (TDMA) · Comparison runs

Earlier simulation · [Current LoRaCell 2G planning figures](../../DATASHEET.md)

The site uses one [24-site trial ledger](loracell-service-seeds.csv) for the radio comparison, receipt deadlines, recovery controls and load curves. A message is confirmed only when the sender receives a recipient receipt before the conversation closes. All six planned turns count. A lost turn can block replies. Group reach counts first reception by each intended listener.

## At 8,439 planned DMs per hour

Each row pools 12 runs per traffic profile. Four traffic seeds run on each of three routes between the hubs. Each run has two scored hours. The aggregate covers 202,536 planned turns per row and profile, including blocked replies. The same client traffic traverses different layouts, so those runs are correlated.

| Network | Confirmed with four busy towns | Confirmed with shifting demand | Shifting runs ≥99% | DM within 10 s | Group listeners within 60 s | Routine readings | Critical reports |
|---|---:|---:|---:|---:|---:|---:|---:|
| LoRaCell 24 | 99.88% | 99.08% | 9/12 | 44.95% | 81.02% | 98.29% | 4,608/4,608 |
| LoRaCell 28 | 99.90% | 99.18% | 9/12 | 46.94% | 87.17% | 98.39% | 4,606/4,608 |
| LoRaCell 36 | 99.93% | 89.11% | 0/12 | 53.41% | 87.65% | 98.42% | 4,604/4,608 |
| LoRaCell 48 | 99.95% | 99.31% | 10/12 | 68.25% | 89.04% | 98.41% | 4,608/4,608 |

Only the first percentage uses the four-town workload. At this load the corresponding shifting-demand receipt estimates for the single-channel comparisons were 60.22% for MeshCore US, 61.32% for Meshtastic MediumFast and 36.97% for LongFast. They use simplified forwarding, retry, channel-sensing and receiver models. These are simulation results for these traffic patterns and RF assumptions, not field measurements or estimates for an existing operator.

**Plan for the busiest town.** One radio per site and four extra hub radios both clear 99% in aggregate. The 36-radio plan dedicates radios to links while every town still has one client radio. It changes the calendar too. In the busiest town 77.15% confirmed, compared with 96.32% in the other 23 sites. Without the recovery package that town confirmed 78.18%. Overall, roughly 533 planned DMs per hour never reached submission, 193 did not arrive after submission and 193 arrived without proof. The 48-radio plan gives busy towns a second private downlink and more feeder capacity. These comparisons cannot assign the difference to radio count alone.

At 7,702.5 planned DMs per hour, 28 and 48 radios each cleared 99% in all 12 shifting runs, versus 10/12 on 24 radios. At 9,801.75, only 2/12 on 24 radios and 3/12 on 28 and 48 did. No interpolated load is a certified limit.

## When two retries tie

The main ledger records each original run. A handset can hold multiple repair records for the same message. When the serial numbers matched, processing order could depend on Python set iteration. Repeating a traffic seed alone does not guarantee the same packet history.

A [separate 99-run comparison](loracell-repair-order.csv) serves ties by last transmission time, oldest first, then channel and copy state. The 96 native runs at 8,439 DMs/h repeat the same planned traffic. Three more diagnostics repeat the high-load cases that exposed the issue. These replays are paired with the original trials and add no independent traffic samples.

| Radios | Shifting confirmed, ordered | Runs ≥99%, original | Runs ≥99%, ordered | Four busy towns, ordered |
|---|---:|---:|---:|---:|
| 24 | 200,627 / 202,536 (99.06%) | 9/12 | 8/12 | 12/12 |
| 28 | 200,842 / 202,536 (99.16%) | 9/12 | 8/12 | 12/12 |
| 36 | 180,481 / 202,536 (89.11%) | 0/12 | 0/12 | 12/12 |
| 48 | 201,137 / 202,536 (99.31%) | 10/12 | 10/12 | 12/12 |

Critical report totals stayed the same. Differences near a pass threshold deserve a replay before using a single run to set admission limits. Two builds of the ordered CSV matched byte for byte using 22 and 19 workers, with the second using PYTHONHASHSEED=71. The ordered replay changes the tie rule only within its own runs. The full historical schedules and the frozen base remain unchanged.

## Trial design

- Four seeds (61305, 61319, 61330, 61342), 416 stationary clients, 24 sites, 12 loads, two demand profiles and three hub topologies. Local Wi-Fi connects co-located radios. LoRa carries all links between sites. Parallel transmissions assume sufficient isolation. Every run spends an hour warming up, two hours measuring conversations, then an hour allowing them to finish.
- Each profile, load and seed must have the same planned conversation fingerprint, local and regional counts, time and area breakdown, sensor demand and listener count on every layout and network. Different demand profiles deliberately change participants and start times. The mesh models allow direct local paths. LoRaCell routes through towers.
- Under `service`, all four LoRaCell placements use compact packing, spare return opportunities, delayed retries and receipt queries. The 24- and 28-radio placements use the two SF10 hub downlinks. The 36- and 48-radio placements retain their physical calendars. They use a separate per-board airtime ledger. The 336 `control` rows cover seven loads with the corresponding hardware calendars and without the recovery package. Run totals are 2,016 service trials and 336 controls.
- [Two venues](loracell-air-venues.csv), [two valleys](loracell-air-passes.csv) and [regional airtime](loracell-air-regional.csv) add 168, 400 and 104 trials on their own eight-seed workloads. The receiver observes overlapping transmissions, including losses at clients, MeshCore ACK airtime and off-path copies. The perfect-sensing sensitivity control knows the busy interval across the full footprint and waits through it with backoff. No ordinary result assumes that knowledge. The venue and hilltop calendars are specific to those physical layouts.
- [Protected restart experiments](../loracell-stagger/findings.md) run the compiled queue controller on 352 residents in a 28-radio ring. The intact 416-client capacity sweeps run the Python scheduler and do not inject a registration storm or execute the controller. Do not pool these populations. Reauthentication checks model radio airtime and protocol state. No firmware, RF timing or cryptographic implementation is qualified.

## Rebuild

Use Python 3.11 from the repository root. The long command runs 3,024 complete network simulations. It requires a new directory and does not read an existing result cache.

```sh
python3.11 -B tools/loracell_refresh.py artifacts/local/comparison-replay --workers 12
python3.11 -B -m unittest discover -s tools -p 'test_loracell_refresh.py'
python3.11 -B tools/loracell_repair_order.py --workers 12 > artifacts/local/repair-check.csv
cmp artifacts/local/repair-check.csv docs/loracell-refresh/loracell-repair-order.csv
python3.11 -B tools/loracell_stagger/summarize_stagger.py
make check-site
```

The site builder verifies complete coverage, nondecreasing deadlines, impossible receipts, listener bounds, the per-run 99% tests and pooled area results. The operator guide also uses a matched check of the 64 busy-load base and home-rescue controller runs. Reproduce the latter with `python3.11 -B tools/loracell_outage.py --levels plus --options base hybrid --workers 6` and join on option, home size, seed and load in [the controller ledger](../loracell-outage-seeds.csv).

Copyright © 2026 Jonathan Yantis. Documentation and code MIT. Original simulation data CC BY 4.0.
