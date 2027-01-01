# Which feeder traffic is worth sending at SF9?

[Simulator guide](../simulator.md#select-sf9-from-observed-feeder-losses) · [Main rates](summary.csv) · [Additional seeds](hold-rates.csv) · [Source](../../tools/loracell_adapt.py)

**Use SF9 selectively for payloads on weaker feeder uplinks.** In this model, `data24` kept mean ten-second listener reach above 52% in all four workloads and recovered 66% of the extra tower transmit time after learning. Leave empty ACKs and status at SF7. Protecting only regional posts and retries (`repair24`) recovered 83%, with a narrow 50.38% result for the smaller group under light traffic.

The results support a scheduling candidate. They leave an important receiver question open. Both policies require a hub to detect an early SF9 transmission or switch to receive a later SF7 transmission in the same reservation. If that proves unreliable, the simpler whole-link switch `link24` cleared 50% in all four averages but saved only 38% of the extra TX.

## Ten-second reach and the cost of SF9

The percentages below count intended listeners reached within ten seconds of publication. The groups have 24 and 104 members including the author. Light traffic averages 670 planned DMs/h and medium traffic 2,771. Each delivery column covers 1,479 posts across 24 runs. TX averages all four workloads after the learning hour.

| Calendar | Light 24 | Light 104 | Medium 24 | Medium 104 | Tower TX s/h | Above two passes | Extra TX saved |
|---|---:|---:|---:|---:|---:|---:|---:|
| `dual` | 34.39% | 39.96% | 32.91% | 37.45% | 5,621.1 | — | — |
| `shared` | 48.50% | 55.38% | 46.74% | 52.25% | 5,647.4 | 0.47% | 93.1% |
| `open` | 50.52% | 53.83% | 46.96% | 53.01% | 5,653.2 | 0.57% | 91.5% |
| `sf9-shared` | 55.16% | 60.89% | 52.27% | 57.80% | 6,000.6 | 6.75% | 0.0% |
| `link30` | 52.24% | 58.42% | 49.79% | 55.67% | 5,799.0 | 3.16% | 53.1% |
| `link24` | 53.42% | 59.07% | 51.40% | 56.96% | 5,856.3 | 4.18% | 38.0% |
| `group24` | 51.69% | 58.19% | 48.67% | 56.01% | 5,654.6 | 0.60% | 91.2% |
| `repair24` | 50.38% | 59.64% | 50.92% | 56.89% | 5,686.9 | 1.17% | 82.7% |
| `data18` | 55.11% | 60.49% | 50.94% | 57.35% | 5,786.5 | 2.94% | 56.4% |
| **`data24`** | **53.01%** | **59.23%** | **52.09%** | **58.20%** | 5,748.5 | 2.27% | 66.4% |

Changing the entire link had a cost. At a 24% trigger, about 10 of 16 links switched and empty SF9 status alone consumed 132 tower TX seconds/h. At a 30% trigger, 7.3 switched and the smaller group fell to 49.79% at medium load. Restricting the switch to the second pass (`split24`) reached 48.34% on that same workload.

**The original 6.7% comparison.** Across all four hours, tower TX rose from 5,620.2 seconds/h on `dual` to 5,997.5 on `sf9-shared`. The selective payload policy used 5,725.1 (+1.87%, recovering 72.2% of the increase). The retry-focused policy used 5,677.0 (+1.01%, recovering 84.9%). The table above removes the learning hour and the final drain hour. On that basis the two policies saved 252 and 314 TX seconds/h respectively against blanket SF9.

## How often did it work?

For `data24`, the last two columns compare individual runs clearing 50% with blanket SF9. The 24-member group at medium load reached 17,721 of 34,017 intended listener deliveries in time, 58 fewer than blanket SF9. The line, ring and star averaged 51.22%, 54.82% and 50.24% respectively. A whole-group deadline is much harder.

| DMs/h | Members | Listener opportunities | By 10 s | By 60 s | Entire group by 60 s | Runs over 50% | Blanket SF9 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 670 | 24 | 34,017 | 53.01% | 94.64% | 66.80% | 18 / 24 | 20 / 24 |
| 670 | 104 | 152,337 | 59.23% | 97.22% | 48.55% | 22 / 24 | 23 / 24 |
| 2,771 | 24 | 34,017 | 52.09% | 93.93% | 65.52% | 15 / 24 | 17 / 24 |
| 2,771 | 104 | 152,337 | 58.20% | 97.07% | 47.53% | 22 / 24 | 20 / 24 |

### Additional traffic seeds

We ran the two candidates and the three references against eight more traffic seeds on the tightest original case, 24 members at medium load. Each row covers 24 runs, 1,419 posts, 32,637 listener opportunities and 133,326 planned DMs (2,778/h). These runs test sensitivity to traffic draws under the same RF assumptions.

| Calendar | Original by 10 s | Additional by 10 s | Additional runs over 50% | DM confirmation | Extra TX saved |
|---|---:|---:|---:|---:|---:|
| `dual` | 32.91% | 33.81% | 0 / 24 | 99.972% | — |
| `shared` | 46.74% | 47.68% | 9 / 24 | 99.970% | 94.0% |
| `sf9-shared` | 52.27% | 55.52% | 18 / 24 | 99.969% | 0.0% |
| `data24` | 52.09% | 52.34% | 16 / 24 | 99.965% | 67.2% |
| `repair24` | 50.92% | 51.09% | 16 / 24 | 99.966% | 83.8% |

The payload policy reached 52.07% on the line, 52.50% on the ring and 52.45% on the star. All 9,216 critical reports met the deadline with `data24` and 9,215 met it with `repair24`. Even blanket SF9 fell below 50% in six individual runs. Treat 50% as a pooled planning target.

### Receiver sensitivity

Two matched stress tests use the original seeds and medium load. With an additional independent 1% chance of a missed receive decision per outer uplink opportunity, `data24` reached **49.21% and 56.20%**. A miss erases the slot including both copies if present. With SF9 charged at its normal cost but given SF7 packet loss, reach fell to **44.00% and 50.50%**. These are separate sensitivities. Neither is a measured receiver error rate.

The [existing RF model](../../tools/loracell_tiers.py) assumes four tiers of outer feeder loss at SF7 (15%, 20%, 25%, 35%) and SF9 (6%, 7%, 8%, 10%). The weakest two tiers also have a one-minute outage every half hour. Across the main runs, `data24` selected 2.6%, 49.7%, 97.0% and 100% of those respective link-hours, or about 10 of 16 links on average. This test cannot establish that those SF9 gains will occur on installed links or that receiver switching will be reliable. Random streams can diverge after scheduling changes, so a small difference between strategies can be sampling noise.

## Impact on other traffic

Each row includes 330,300 planned DM turns, 1,597,440 routine samples, 36,864 critical reports and 5,916 regional posts across the four main workloads. No additional traffic seeds or receiver stress cases enter this table.

| Calendar | Confirmed DMs | Confirmation | Receipt by 60 s | Routine collected | Fresh | Critical by 180 s | Everyone by 60 s | Everyone by 1 h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `dual` | 330,179 | 99.963% | 91.738% | 98.713% | 81.376% | 36,862 | 2,845 | 5,742 |
| `shared` | 330,175 | 99.962% | 91.881% | 98.709% | 81.361% | 36,860 | 3,292 | 5,723 |
| `sf9-shared` | 330,197 | 99.969% | 92.316% | 98.729% | 81.346% | 36,864 | 3,365 | 5,725 |
| `data24` | 330,186 | 99.965% | 91.914% | 98.735% | 81.392% | 36,864 | 3,378 | 5,730 |
| `repair24` | 330,192 | 99.967% | 91.856% | 98.715% | 81.388% | 36,864 | 3,350 | 5,727 |

All 96 `data24` runs confirmed at least 99% of DMs. The lowest was 99.63%. Against blanket SF9, 11 fewer DMs returned receipts, and the share of DMs delivered within ten seconds went from 66.98% to 66.66%. Other groups lost 47 receptions out of 313,572. Routine collection gained 97 readings. Priority DM confirmations were unchanged at 36,861. The busiest board reached 887 seconds in a rolling hour against the modeled 1,800-second budget. Only 12 of 5,916 regional posts reached **every listener** within ten seconds.

## How the link decides

Each of the 16 outer towers starts at SF7. Only the feeder uplink to its hub is eligible. The tower notes a new SF7 data sequence and checks its local outstanding list two scheduled uplink positions later, after two reverse opportunities. A missing ACK counts once. Retries, empty status packets and SF9 successes are excluded. This measures **unconfirmed first attempts**. A missed reverse ACK or a missed local transfer can also cause a miss. The sender never reads the simulated loss probability or the hub's decode record.

The tower evaluates the link once per hour. It requires 24 new samples, carrying a smaller sample forward without changing the decision. `data24` promotes at 24% missing and demotes below 18%. The other suffixes use the same six percentage points of hysteresis. A long outage can still disrupt the link. The first scored decision uses observations from the warm-up hour.

- **Whole link** (`link24`, `link30`). The hub resets to SF7 each hour. The tower requests SF9 through a flag assumed to fit in the existing protected envelope. The first uplink of each minute and the first uplinks of beats 2–4 of the hour remain SF7. A promoted link sends the flag there even if it needs a 52-byte status packet. Until a flag arrives the hub misses SF9 traffic. The simulator charges the missed transmissions and normal retries. `split24` limits SF9 to the second pass.
- **Selected packets** (`data24`, `data18`). Only promoted links can send at SF9. Regional posts qualify in every position. Other payloads qualify in three out of four positions. The fourth stays available for SF7 evidence. Empty status always uses SF7. `repair24` qualifies only regional posts and custody retries. `group24` qualifies regional posts alone. The original queue priority, retry timers and packet order apply.
- **Receiver assumption for selected packets.** Each hub listens for SF9 at the start of the 202.288 ms slot. If no start is detected in 30 ms, it has 30 ms to retune for SF7 at +60 ms. A 104-byte SF9 packet and guard occupy 202.288 ms. Two eligible 72-byte SF7 transmissions with guards occupy 140 ms after the offset. The sender freezes the packet at slot start and uses one format. Delivery occurs at the existing receive cutoff. This rule requires neither a new grant nor simultaneous reception. It would need a reliable preamble decision and retune on a real radio. The experiment charges the existing reservation and actual TX time. It gives no additional slots for quieter RF and does not measure receiver power.

The `open` control uses the staggered SF9-capable layout and its shorter batches with every outer uplink sent at SF7. `shared` uses the earlier SF7 layout. Comparing them captures the effect of the new reservation sizes, ordering and batch limits. All adaptive cases inherit the [earlier access experiment](../loracell-express/findings.md), including the 15 ms local staging lead, 30 ms guards, two bounded spare broadcasts, and a second copy for isolated regional SF7 packets. The two copies share their outcome half the time. There are no new group receipts.

## Traffic and accounting

The [24-site model](../../tools/loracell_adapt.py) has 416 clients, four dual-radio hubs, four busy towns and 16 outer sites. Inter-site links use LoRa. Wi-Fi stays inside each tower. Each main comparison covers light and medium dynamic traffic, two group sizes, three backbone graphs and eight seeds. There are also 8,320 routine sensor readings and 192 critical reports per network-hour, other groups and weather. Each four-hour run scores the middle two hours. Matches reuse the offered workload, including blocked DM replies. Listener results, reruns of a seed and members of one group are correlated.

A DM counts as confirmed when its receipt returns to the sender before the conversation closes one hour from the opener. Routine collection counts arrivals by run close. Fresh readings arrive in under three minutes. Critical reports have a 180-second deadline. Group reach counts first delivery to each intended listener within ten seconds of publication. It includes time waiting to upload. A post reaching the entire group counts once in the separate `all*` columns.

Tower TX sums concurrent transmissions across radios, including control traffic. The previous 6.7% used all four hours. The main comparison also reports the middle two hours, since learning on inexpensive SF7 can make a full-run average look better. For either window the recovered share is (blanket SF9 TX − candidate TX) / (blanket SF9 TX − original two-pass TX). The percentage applies only to the additional TX.

## Reproduce

Use Python 3.11 from the repository root. The [driver](../../tools/simulate.py) adds all three references for each selection. Use new output names on each run.

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/feeders.XXXXXXXX)
run_feeder_study() {
  name=$1
  shift
  python3.11 -B tools/simulate.py feeders "$out/$name.csv" --summary "$out/$name-rates.csv" \
    --graphs star line ring --workers 8 --seeds 61305 61319 61330 61342 61343 61353 61356 61359 \
    "$@"
}
run_feeder_study main --loads eighth half --modes open link24 link30 group24 data18 data24 repair24
run_feeder_study risk --loads half --modes data-flat data-loss
run_feeder_study split --loads half --members 24 --modes split24
python3.11 -B tools/simulate.py feeders "$out/hold.csv" --summary "$out/hold-rates.csv" \
  --graphs star line ring --workers 8 --loads half --members 24 --modes data24 repair24 \
  --seeds 61401 61402 61403 61404 61405 61406 61407 61408
~~~

The [main ledger](runs.csv) counts repeated controls only once, using calendar, graph, seed, load and membership as the key. Its 1,080 trials include 288 freshly replayed controls that matched the common columns of the previous ledger. One integrated rerun of all 13 modes at medium load (ring, 24 members, seed 61305) matched every saved column and adds no observations. The [additional trials](hold.csv) use distinct seeds and stay separate. See [pooled rates](summary.csv), [additional rates](hold-rates.csv), [tests](../../tools/test_loracell_adapt.py) and [model limits](../loracell-simulator-verification.md). These are Python scheduling results. No firmware, radio measurements or published website comparisons changed.

© 2026 Jonathan Yantis. Text and code MIT. Original simulation datasets CC BY 4.0.
