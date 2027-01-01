# How much do spare broadcasts help regional chat?

[Run the study](../simulator.md#5-regional-group-delivery) · [Results](summary.csv) · [Individual trials](runs.csv) · [Source](../../tools/loracell_groups.py)

**Keep multicast and its late recovery pass.** For light to medium service, offer up to two extra downlinks in vacant slots at each participating cell. This was the most consistent way to get a post to the entire group within a minute. Leave per-recipient returns and accelerated backhaul retries as experiments. The existing service comparison stays reproducible.

With 28 radios under light load, 249 of 741 posts reached all 103 intended listeners within a minute, up from 150. In 11 of 12 matched trials more posts reached everyone by that deadline. The remaining trial tied. The average share of listeners reached in a minute rose just 0.11 percentage points. These two measures answer different questions for a chat group.

## What changes for readers

Each comparison below goes from the service baseline to spare multicast. Values are percentages. A 24-member group has 23 intended listeners per post. The 25-member run tests exactly 24 listeners. The site's 103-listener example has 104 members. The 28-radio layout adds a radio at each of four hubs in the 24-site network.

| Load and membership | Heard by 10 s | Heard by 60 s | Everyone by 60 s | Everyone by 180 s | Everyone by 1 h |
|---|---:|---:|---:|---:|---:|
| Light, 24 spread | 11.78 → 12.91 | 90.42 → 90.61 | 42.78 → 50.34 | 80.70 → 85.69 | 99.46 → 100.00 |
| Light, 24 in pairs | 19.94 → 22.23 | 92.23 → 92.82 | 67.21 → 73.55 | 82.86 → 85.29 | 99.33 → 99.46 |
| Light, 25 spread | 12.90 → 13.88 | 91.32 → 92.18 | 44.53 → 53.98 | 82.19 → 85.96 | 98.65 → 99.60 |
| Light, 104 | 18.43 → 16.87 | 94.77 → 94.88 | 20.24 → 33.60 | 51.55 → 62.21 | 87.99 → 89.61 |
| Medium, 24 spread | 11.78 → 12.56 | 90.49 → 91.12 | 45.34 → 50.61 | 80.30 → 84.89 | 99.33 → 100.00 |
| Medium, 25 spread | 11.28 → 11.53 | 89.60 → 90.00 | 42.51 → 48.04 | 78.68 → 84.21 | 99.06 → 100.00 |
| Medium, 104 | 15.40 → 15.49 | 94.29 → 94.74 | 19.97 → 31.98 | 51.28 → 61.40 | 87.99 → 90.42 |

Light and medium traffic included about 656 and 2,746.5 planned DMs/h respectively, plus 8,320 routine readings and 192 critical reports/h. Each arm scored 741 regional posts across 24 network-hours. The same posts and member placement are used on both sides of each comparison. Posted traffic is constant across DM loads. We did not sweep heavy regional posting rates.

**The first ten seconds remain a transport problem.** Under light load with 103 listeners, the baseline sender reached its tower in time for 91.50% of listener opportunities. Only 31.43% had the post at their serving tower, 21.25% had a first downlink there and 18.43% actually received it. The spare policy reached 16.87% in ten seconds in this case. An additional downlink cannot send a post that has yet to arrive. The next latency experiment should move feeder and backbone turns closer to the relevant access and delivery windows.

## What the extra service costs

The 103-listener case below uses 28 radios. The last column totals optional transmit seconds per network-hour across all access radios. At light load that was 3.90 seconds per access radio on average. Total tower transmit time increased from 4,670 to 4,762 seconds per network-hour, about 2%. Existing congestion controls reduced optional work as load rose.

| Planned DMs/h | Everyone by 60 s | DM receipts by close | Routine sensors | Critical by 180 s | Other groups by close | Extra TX s/h |
|---|---:|---:|---:|---:|---:|---:|
| 656 | 20.24 → 33.60 | 99.94 → 99.94 | 98.81 → 98.82 | 99.98 → 99.98 | 99.45 → 99.75 | 93.7 |
| 2,746.5 | 19.97 → 31.98 | 99.97 → 99.97 | 98.78 → 98.76 | 99.96 → 99.96 | 99.61 → 99.62 | 83.3 |
| 5,630 | 18.22 → 24.29 | 99.82 → 99.80 | 98.66 → 98.64 | 99.96 → 99.98 | 99.43 → 99.41 | 68.7 |
| 8,439 | 11.34 → 14.71 | 99.16 → 99.17 | 98.40 → 98.41 | 99.96 → 99.98 | 99.11 → 99.05 | 58.3 |

The network-wide totals hide variations between cells. The 24-member light spread case missed one of 4,608 critical sensor deadlines with spare service and zero in the baseline. The 104-member light case missed one in each arm. The results support a bounded trial. They do not establish zero impact on other services.

## What if the cell addresses each listener?

The table covers two members per cell in 12 cells, with 28 radios in the region. The sender's cell has one other listener. All other participating cells have two. The last column measures all client TX seconds per network-hour. Each row scores 741 posts.

| DMs/h | Policy | Heard by 60 s | Everyone by 60 s | Everyone by 180 s | Everyone by 1 h | DM receipts | Client TX s/h |
|---|---|---:|---:|---:|---:|---:|---:|
| 656 | `base` | 92.23 | 67.21 | 82.86 | 99.33 | 99.94 | 357.4 |
| 656 | `early` | 93.34 | 72.06 | 80.97 | 99.33 | 99.97 | 357.0 |
| 656 | `spare` | 92.82 | 73.55 | 85.29 | 99.46 | 99.90 | 357.2 |
| 656 | `ack2` | 92.18 | 69.91 | 90.69 | 100.00 | 99.91 | 415.2 |
| 5,630 | `base` | 86.48 | 58.70 | 77.46 | 98.79 | 99.82 | 984.6 |
| 5,630 | `early` | 87.20 | 64.24 | 77.46 | 99.06 | 99.81 | 985.7 |
| 5,630 | `spare` | 88.30 | 65.59 | 80.57 | 99.86 | 99.80 | 985.6 |
| 5,630 | `ack2` | 87.69 | 58.16 | 85.02 | 100.00 | 99.76 | 1034.0 |

Local unicast returned 32,941 receipts for 32,990 addressed jobs in the light trial, counting the entire runtime. All 741 scored posts reached every intended listener by the hour. This option helped more posts reach every listener within three minutes. It increased client TX time by 16.2% and lagged spare multicast on whole-group reception at one minute. With just one member per cell, the corresponding one-minute figures were 46.42% with local receipts and 50.34% with spare broadcasts. Ordinary chat does not justify a second receipt procedure on this evidence.

## Does it scale across layouts?

All four layouts use the same 416 clients, three topologies and four traffic seeds. Here is light traffic with 103 listeners.

| Radios | Heard by 10 s | Heard by 60 s | Everyone by 60 s | Everyone by 180 s | Extra TX s/h |
|---|---:|---:|---:|---:|---:|
| 24 | 11.27 → 11.98 | 91.57 → 91.82 | 14.84 → 25.78 | 52.36 → 62.21 | 92.1 |
| 28 | 18.43 → 16.87 | 94.77 → 94.88 | 20.24 → 33.60 | 51.55 → 62.21 | 93.7 |
| 36 | 31.25 → 32.24 | 94.33 → 94.12 | 13.50 → 25.78 | 47.10 → 60.32 | 86.1 |
| 48 | 35.79 → 38.08 | 94.88 → 95.07 | 17.68 → 29.28 | 47.77 → 60.32 | 88.5 |

At 8,439 planned DMs/h, several layouts had worse whole-group reach by the hour even as one-minute delivery improved. On 24 radios it fell from 84.48% to 82.05%, on 36 from 57.62% to 56.95% and on 48 from 82.73% to 81.92%. The 36-radio layout returned only 89.17% of DM receipts with the new policy. Additional radios cannot compensate for every routing or scheduling bottleneck. Keep the busy cases under review before changing the shared service default.

## How much logic earns its place?

This smaller screen pairs the first two seeds, three graphs and both the 24- and 28-radio plans under light load. Each policy has 726 regional posts with 103 listeners. The last column excludes backbone retries and measures optional downlink cost only.

| Policy | Heard by 10 s | Heard by 60 s | Everyone by 60 s | Everyone by 180 s | Everyone by 1 h | Extra TX s/h |
|---|---:|---:|---:|---:|---:|---:|
| `base` | 15.07 | 93.99 | 19.70 | 53.99 | 78.10 | 0.0 |
| `early` | 13.74 | 94.69 | 29.34 | 53.86 | 77.27 | 0.0 |
| `one` | 13.64 | 94.31 | 28.93 | 61.16 | 80.03 | 46.8 |
| `spare` | 13.91 | 93.95 | 33.20 | 64.60 | 82.37 | 91.9 |
| `quick` | 13.61 | 93.33 | 20.11 | 52.07 | 76.58 | 0.0 |

Moving the fourth pass earlier is the cheapest timing change. It gives up late coverage. One extra copy after the third kept more of the recovery benefit for about half the optional airtime. Using both opportunities helped the entire group and cost roughly another two seconds per access radio per hour in this screen. The faster link retry had little effect on one-minute completion.

The study contains 1,140 runs. All 156 original-roster baselines matched the [website trial ledger](../loracell-refresh/loracell-service-seeds.csv) on DM traffic signature, planned DMs and intended group receptions. With stable repair ordering, 147 of 156 also matched the one-minute listener count exactly and 145 matched the final DM receipt count. All comparisons here use a fresh baseline under the same ordering as the candidate.

## How capacity is used

The [published service scheduler](../loracell-refresh/findings.md) already sends three regional broadcasts in successive beats, normally waits nine beats after the third for a fourth pass, then allows clients to report missing posts through the existing repair procedure. Subscribers listen each beat in this model. These experiments change native regional group delivery only. The separate [legacy backhaul mode](../loracell-discovery/capacity.md) carries no part of the trial.

| Trial | Rule |
|---|---|
| `base` | Keep the service calendar, including the late pass. |
| `early` | When the existing local spare-capacity indicator is on after the third copy, bring the fourth forward to the next beat. This is a timing change with no added planned copy. |
| `one` | Keep all four passes. Offer one additional broadcast in the first two beats after the third. |
| `spare` | Same as `one`, plus an optional copy on a different hopping position in the remainder of the first beat. |
| `quick` | On an empty link queue, retry one pending parcel containing regional traffic after a reply opportunity passed without confirmation. At most once per parcel and per 60 seconds per transmitting radio. Existing custody and timeouts remain. |
| `ack2` | When spare service is enabled and the cell has one or two recipients, use the existing private delivery and return schedule for each. Consume the receipt at that tower and cancel further retries for that recipient. Other cells retain multicast. |

The two spare policies use the existing local load indicator, which looks back up to 12 beats. Requests expire if the window closes or the ordinary copy has moved on. A tower can send at most one optional group copy per beat, and only in an empty downlink with less than half its normal local allowance used. Private traffic, receipts, ordinary multicast, scheduled repairs and existing optional DM work have priority. The copy occupies the entire transmission, forcing no other packet to share its fade. A duplicate cannot create more duplicates. The original delayed copy and missed-post recovery remain scheduled.

Extra downlinks are capped at **12 TX seconds per access radio over 361 beats**. The experiment also checks the existing rolling TX counter before transmission and retains the physical board checks. That 12-second cap is an experimental allocation of 0.67% of the simulator's 1,800 s/h planning allowance. It is separate from regulatory limits. A site with additional backhaul radios receives no additional group copy budget. Optional copy decisions use only scheduling information at the tower. Missing-post repair still requires a real simulated uplink.

An `ack2` receipt confirms the local hop for that subscriber, including when the publisher is served by another tower. It never goes to the publisher. The initial private delivery uses ordinary service and may consume a slot that a broadcast would have shared. Local receipt trials include the cost of private scheduling and retries. They do not establish authenticated per-user group delivery on physical devices.

## Reading the evidence

- [Pooled results](summary.csv) give percentages of planned events summed before division. [Individual trials](runs.csv) retain the counts, seed, traffic and membership signatures. A row scores the middle two hours of a four-hour run. RF accounting covers all four hours, including warm-up and drain. `tower_s_h` and `client_s_h` sum seconds across their respective radios, including simultaneous transmissions. `extra_s_h` counts only optional broadcasts. `fast_budget_s_h` is the scheduled upper bound for optional link retries. `worst_extra_s` is a single access radio's maximum rolling extra spend.
- `reach60` counts first reception across all listener and post combinations within 60 seconds. `all60` counts posts heard by every intended listener at that deadline. `all3600` uses one hour from publication. The denominator includes missed uploads. The publisher is excluded. Repeated deliveries count once. Group reach is known to the simulator, and no end-to-end group receipts are transmitted.
- `up10`, `ready10` and `first10` are listener-weighted shares at sender uplink, destination tower and first cell transmission. In unicast trials the last of those counters records the first addressed transmission in that cell. `proof` requires a recipient receipt at the DM sender by the six-turn conversation deadline. `critical` counts critical sensor arrivals within three minutes. `routine` counts collected routine readings and `fresh` counts those under three minutes. `other_groups` pools weather and event listeners.
- Groups have fixed membership within a run. The 104-member group retains the website roster. The smaller spread group samples one member in each cell, with a second member in the first hub for the 25-member variant. The paired group includes two members per site at four hubs and eight SR sites. Original post times are retained. Originating clients are remapped within the smaller roster. The paired placement changes which sites publish and participate. Compare policies within each placement. RF geometry and how often slow links are used can matter more than group size.
- The study uses the dynamic 416-client workload and ranked demand shifts. It reuses the [ordered repair replay](../../tools/loracell_repair_order.py) to resolve tied repair jobs. Common seeds match inputs. Adding transmissions or changing their order can advance random draws for unrelated packets. These simulations couple scheduling and RF outcomes. Small differences can reflect run variation. Four traffic seeds across three graphs give 12 runs, with correlated copies and recipients. Do not interpret thousands of listener counts as independent trials. See [model limits](../loracell-simulator-verification.md).

## Reproduce

The [driver](../../tools/loracell_groups.py) accepts one or more radio plans, topologies, loads, group sizes and policies. The [simulator guide](../simulator.md#5-regional-group-delivery) gives a small first run. For example, replay the 28-radio service comparison with four seeds and print its saved rates.

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/group-check.XXXXXXXX)
python3.11 -B tools/simulate.py groups "$out/runs.csv" --summary "$out/summary.csv" \
  --graphs star line ring --plans range4 --members 104 \
  --loads eighth half event plus --policies base early spare \
  --seeds 61305 61319 61330 61342 --workers 8
~~~

Each configuration pools the star, line and ring backbones. The table identifies the matched subsets. A two-seed subset uses 61305 and 61319. Four seeds add 61330 and 61342. Plans `range`, `range4`, `faster` and `expanded` mean 24, 28, 36 and 48 radios respectively.

| Members and placement | Plans | Loads | Policies | Seeds |
|---|---|---|---|---:|
| 104 spread | All four | eighth, event, plus | base, early, spare | 4 |
| 24 spread | All four | eighth, event, plus | base, early, spare | 2 |
| 24 spread | 24, 28 | eighth, event, plus | ack2 | 2 |
| 24 pairs | 24, 28 | eighth, event, plus | base, early, spare, ack2 | 2 |
| 24 spread and pairs | 28 | eighth, event | base, early, spare, ack2 | 2 additional |
| 24 and 104 spread | 28 | half | base, early, spare | 4 |
| 25 spread | 28 | eighth, half | base, spare | 4 |
| 104 spread | All four | eighth, event | quick | 2 |
| 24 and 104 spread | 24, 28 | eighth, event | one | 2 |

© 2026 Jonathan Yantis. Text and code MIT. Original simulation datasets CC BY 4.0.
