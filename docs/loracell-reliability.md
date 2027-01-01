# LoRaCell 2G (TDMA) · Earlier study of a 99% receipt target for 24 sites

The [operator datasheet](../DATASHEET.md#messaging) uses today’s 99.9% target.

29 December 2026 · Jonathan Yantis · [MIT](../LICENSE). Original simulation CSVs and derived tables are licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

**Start planning around 7,600 private messages an hour across the region.** At a target of 7,656, the test averaged 7,642.5 planned DMs/h and 7,600.7 confirmed/h. All 48 runs cleared 99%. The lowest passed by only 0.029 percentage points. A separate lighter run at a target of 6,960 missed, so this observation cannot guarantee performance at lower loads.

## What changed

The [original](loracell-regional.md) and [three-opportunity](../tools/loracell_assigned.py) tests use the same 36 radios, 416 clients, placement and traffic. Each of four medium-range hubs has three radios. Each of four busy towns has a short-range access radio and a dedicated feeder radio. Sixteen quiet sites use one radio each. There is no internet backhaul. Every LoraCell DM goes through a tower. Local Wi-Fi stages messages between radios at the same site.

The new access schedule assigns the 24 clients in each busy town to three groups of eight. Nine uplink waves per ten-second beat give each client three opportunities. The grant repeats and an ordinary receipt uses the client's next assigned uplink. The original protected sensor slots remain. Dedicated town links get three SF9 exchanges per beat. The shorter shared SF7 windows now rotate among quiet sites. Neighbor rescue between different schedules is disabled. These changes are bundled in the three-opportunity comparison.

[Selective repeats](../tools/loracell_reliability.py) change one more decision. On the first downlink to an awake town client with at least 6 dB of estimated margin, skip the eager second copy of an ordinary private message. Keep feedback repair, spare-capacity retries and the recipient's receipt. Keep the earlier treatment for marginal receivers, sleeping clients, urgent traffic, receipts and group posts. The tower uses its existing estimate and schedule, with no knowledge of whether that first copy succeeded. No extra RF gain or airtime is assumed.

At 8,443.5 planned DMs/h on the star, three opportunities with automatic repeats delivered 66,939 of 67,548 DMs but 1,301 deliveries lacked receipts. Selective repeats confirmed 67,202. This is a downlink scheduling improvement on the same hardware. It does not add backhaul bandwidth.

## Receipts and conversations

Every conversation plans six DMs. Each reply depends on receipt of the preceding message at the recipient. Blocked replies remain in the denominator. Confirmation requires the sender to get a receipt within one hour of the opener. The one-minute measure starts at the individual message's generation. Each seed has one hour of warm-up, two scored hours and one hour of drain.

| Selective repeats | Lower workload | Higher workload |
|---|---:|---:|
| Target DMs/h | 7,656 | 8,352 |
| Actual planned DMs/h | 7,642.5 | 8,327.4 |
| Confirmations / planned | 729,668 / 733,680 | 794,623 / 799,434 |
| Confirmed by close | 99.45% | 99.40% |
| Runs at or above 99% | 48 / 48 | 46 / 48 |
| Lowest run | 99.03% | 98.87% |
| Confirmed within a minute | 90.22% | 88.61% |
| All six receipts | 120,972 / 122,280 (98.93%) | 131,666 / 133,239 (98.82%) |
| Local delivery within ten seconds | 88.40% | 87.80% |
| Intersite delivery within ten seconds | 29.85% | 27.28% |
| Routine readings collected | 787,627 / 798,720 | 787,252 / 798,720 |
| Critical reports collected | 18,424 / 18,432 | 18,424 / 18,432 |
| Urgent DMs confirmed | 18,406 / 18,432 | 18,381 / 18,432 |
| Regional listener deliveries within a minute | 249,875 / 296,949 | 247,281 / 296,949 |

These are pooled counts over three topologies and 16 traffic seeds, or 96 scored region-hours per workload. Each seed's conversations repeat across all three graphs. The 48 runs are paired by traffic, so they do not represent 48 independent demand traces. The workload includes 8,320 routine readings, 192 alarms and 192 urgent messages per hour, plus group chat and weather. Ordinary sensor reports and group posts require no endpoint receipts. Alarm delivery and urgent DMs have separate denominators.

The [main sweep](loracell-selective.csv) uses seeds 1710, 1711, 83171 and 83172. The [second batch](loracell-selective-check.csv) uses 49111–49114. The [validation batch](loracell-selective-validation.csv) uses 57101–57108. The two workloads above are the only ones tested across all 16 seeds. Each aggregate CSV has a companion file ending in `-seeds.csv`.

## Where the curves cross

The table gives the last passing load and the next lower-than-99% result in the main four-seed sweep. It uses rounded planned DMs/h. Each pair brackets a change in the pooled result. Traffic varies between samples, and the test grids differ by schedule.

| 24-site graph | Original | Three opportunities | Selective repeats |
|---|---:|---:|---:|
| Star | 6,872 → 7,049 | 7,778 → 7,895 | 9,387 → 9,899 |
| Line | 7,049 → 7,208 | 7,589 → 7,778 | 9,387 → 9,899 |
| Ring | 7,049 → 7,208 | 7,589 → 7,778 | 9,387 → 9,899 |

At 9,387 planned DMs/h the average by topology was 99.02–99.20%, but only eight of twelve runs cleared 99%. At 9,899, three of twelve did. Four fresh seeds at the latter nominal workload averaged 9,644 DMs/h and nine of twelve runs passed. The main schedule comparison gains 21–24% in the highest tested passing load over three opportunities with automatic repeats. The load range around 9,400 leaves little room for an unlucky mix of users.

[Original sweep](loracell-overload.csv) · [Three opportunities](loracell-assigned.csv) · [Additional checks](loracell-assigned-check.csv) · [Finer load steps](loracell-reliability.csv)

## Where to put more radios

[Matched hardware and loss controls](loracell-radio-steps.csv) at 8,444 planned DMs/h use the same four seeds and three layouts. Every placement keeps the separate backbone radio at each hub.

| Placement | Radios | Confirmed by close | Readings collected |
|---|---:|---:|---:|
| One shared feeder lane per hub | 28 | 63.57–63.61% | 75.36–75.42% |
| Two rotating lanes per hub | 32 | 73.33–73.49% | 75.75–75.91% |
| Two lanes with one reserved for the town | 32 | 93.04–93.41% | 97.20–97.30% |
| Three rotating lanes per hub | 36 | 92.59–92.89% | 80.50–80.72% |
| Dedicated town radios, original access, shared lanes for quiet sites | 36 | 92.49–93.23% | 97.24–97.48% |
| Same hardware, three opportunities | 36 | 97.17–97.35% | 98.39–98.51% |
| Same hardware, selective repeats | 36 | 99.35–99.49% | 98.38–98.47% |

A reserved town lane helps more here than a third rotating lane. The dedicated town board frees the access radio for the new schedule. Adding the board with the old access schedule makes little difference to total receipts. The original sweep lets town clients share short feeder opportunities too. The matched placement control reallocates those to quiet sites before changing the access schedule.

Adding 20 percentage points to every modeled LoRa feeder and backbone erasure probability, capped at 100%, left selective repeats at 99.34–99.39% by close. One-minute receipts fell from 85.91–89.34% to 59.31–64.11%. Independent erasure sensitivity does not model co-site receiver overload, wideband interference or correlated site failures.

## Limits and reproduction

The [two-site channel check](../tools/loracell_site.py) allows eight access cells total across two venues and up to four backhaul links. It reserves three logical positions per access cell and two per link to cover packets straddling a 400 ms boundary. Three links take 30 of 32 positions and four take all 32. This is a conservative allocation check for that fixture. The regional simulations assume spatial reuse and adequate antenna isolation. They do not prove collision-free operation, regulatory compliance or a maximum number of real cells. The 30 ms guard, PPS-backed towers and simulated link margins need hardware validation.

The [mesh field audit](loracell-field-audit.md) distinguishes counter rates from end-to-end delivery. The [receiver sweep](loracell-receiver.csv) accounts for audible overlaps at clients and tests alternative direct reach on MeshCore. The [DM-only control](loracell-dm-control.csv) removes routine samples, alarms, urgent DMs, groups and weather while retaining each schedule and its control overhead. On the star at 692 planned DMs/h this changes MeshCore confirmation from 68.69% to 85.70%. At 8,444 the change is from 61.11% to 63.04%. Direct paths, firmware queueing, channel sensing, packet sizes, capture and real traffic mix remain significant uncertainties. The comparison uses 24 single-channel mesh repeaters and 36 LoraCell radios with coordinated reuse.

[Reproduction commands and site checks](../sites/loracell/PUBLISH.md) · [Offline comparison](../sites/loracell/public/compare.html#limits). The experiments leave the frozen v1 profile and firmware targets unchanged.
