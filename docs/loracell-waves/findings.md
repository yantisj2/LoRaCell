# Can a regional group post cross the network in one beat?

[Run the experiment](../simulator.md#coordinate-feeder-and-backbone-turns) · [Results](summary.csv) · [Path checks](paths.csv) · [Scheduler](../../tools/loracell_waves.py)

**Try two coordinated passes at dual-radio hubs.** Each pass collects traffic from the outer sites, moves it across the backbone, then sends it toward the destination cells in time for a downlink. Holding one existing hub downlink until the end of the second pass gave the best early reception overall. The simpler two-pass schedule preserved more whole-group completions by the hour. Keep both as trial calendars. No published service default changed.

## What a listener experiences

Each pair below compares the current schedule with two passes and the late hub downlink (`late`). Values are percentages. The first three columns of results count listeners. The last two count complete posts. The 24- and 104-member groups have 23 and 103 intended listeners respectively.

| Planned DMs/h | Members | Same beat | Within 10 s | Within 60 s | Everyone by 60 s | Everyone by 1 h |
|---:|---:|---:|---:|---:|---:|---:|
| 670 | 24 | 6.49 → 17.75 | 13.04 → 36.96 | 90.94 → 92.22 | 51.32 → 56.25 | 99.86 → 99.26 |
| 670 | 104 | 8.77 → 19.66 | 16.59 → 41.45 | 95.24 → 96.71 | 37.93 → 41.65 | 94.66 → 94.05 |
| 2,771 | 24 | 6.45 → 15.80 | 12.54 → 32.83 | 90.45 → 91.73 | 50.64 → 54.97 | 99.53 → 99.05 |
| 2,771 | 104 | 8.28 → 17.97 | 15.54 → 40.12 | 94.11 → 95.43 | 35.63 → 39.96 | 94.19 → 93.85 |

Each row covers 1,479 posts, 48 scored network-hours and 24 matched runs per schedule. The same traffic seeds are reused across the two sizes and loads. Ten-second reach improved in all 96 comparisons. Only **one of 5,916** post instances reached everyone within ten seconds with `late`. The current schedule had zero.

**The bottleneck is getting a post to the right cell in time.** Across the two loads, the fraction already at the destination tower within ten seconds rose from 19.1% to 40.7% for 24 members and from 28.1% to 49.3% for 104 members. For the larger group, 89.8% had reached the sender's tower, 44.7% had a first destination downlink and 40.8% were heard by the deadline under `late`.

The [complete route check](paths.csv) excludes local posts, hub endpoints and pairs of sites sharing a hub. Every counted path needs an uplink, both feeders, at least one backbone hop and a downlink.

| Load | Members | Listener opportunities | Heard in publication beat | Heard within 10 s |
|---|---:|---:|---:|---:|
| Light | 24 | 19,125 | 5.52 → 17.42 | 11.96 → 35.45 |
| Light | 104 | 53,550 | 5.87 → 17.87 | 12.79 → 34.65 |
| Medium | 24 | 19,125 | 5.56 → 15.81 | 11.47 → 32.02 |
| Medium | 104 | 53,550 | 5.80 → 16.68 | 12.32 → 34.19 |

## What the extra turn is worth

The two passes without a late hub downlink (`dual`) reached **34.39% and 39.96%** of listeners within ten seconds under light load, then **32.91% and 37.45%** under medium load, smaller group first. The late downlink uses the same number of scheduled turns. It improved three of these four results. Across the four cases it added seven whole-group completions by one minute but lost 30 by the hour compared with `dual`.

| Light and medium service pooled | Current | Two passes | Two passes with late hub downlink |
|---|---:|---:|---:|
| DMs delivered within 10 s | 58.67% | 65.56% | 65.70% |
| DM receipt back within 60 s | 90.52% | 91.74% | 91.72% |
| Confirmed by close, of 330,300 planned DMs | 330,184 | 330,179 | 330,213 |
| Critical DMs missing confirmation, of 36,864 | 0 | 3 | 4 |
| Critical sensor deadlines missed, of 36,864 | 11 | 2 | 3 |
| Routine readings collected, of 1,597,440 | 1,576,917 | 1,576,874 | 1,576,881 |
| Routine readings under 180 s | 81.40% | 81.38% | 81.37% |
| Other group receptions, of 313,572 | 312,606 | 312,516 | 312,467 |
| Everyone within 60 s, of 5,916 | 2,596 | 2,845 | 2,852 |
| Everyone within 180 s | 4,460 | 4,426 | 4,395 |
| Everyone within 1 h | 5,742 | 5,742 | 5,712 |
| Tower TX seconds per network-hour | 5,546 | 5,620 | 5,614 |
| Client TX seconds per network-hour | 488 | 486 | 485 |

Every light and medium trial cleared 99% overall DM confirmation with both candidates. The lowest `late` result was 99.63%. Aggregate gains hide small regressions. For example, the medium 24-member trial set missed three critical sensor deadlines with `late` and one with the current calendar. The late option added 68 tower TX seconds per network-hour, about 1.23%. Radio listening time and co-site interference still need separate assessment.

## Which changes mattered?

The following checks use just the original four seeds, three backbones and 741 regional posts per case. Light traffic here averaged 655.5 planned DMs/h.

- **Ordering.** With the same scheduled capacity, reversing the feeder directions reduced ten-second reach from 33.37% to 19.74% for 24 members and from 39.07% to 30.05% for 104 members. Both comparisons use `dual` as the aligned schedule.
- **Parallelism.** Dividing the outer sites between passes (`split`) achieved 15.43% and 23.07%. The original calendar achieved 12.91% and 16.87%. Most of the improvement needs the second opportunity at each site.
- **Optional broadcasts.** Without the spare downlinks, moving from the original schedule to `dual` improved ten-second reach from 11.78% to 32.81% and from 18.43% to 37.60%. For 104 members, enabling the spare copies with `dual` raised one-minute completion from 22.27% to 34.41%.
- **Placement.** With 24 members in pairs at 12 sites, `late` raised light-load ten-second reach from 22.23% to 38.95%. With exactly 24 listeners and a sender at 24 sites, it rose from 13.88% to 33.27%.

## Where it breaks down

At 5,630 planned DMs/h, `late` increased ten-second reach from 11.18% to 31.52% and from 14.36% to 37.05%. At 8,439 DMs/h those figures were 9.10% to 27.91% and 11.81% to 31.29%. These are four-seed comparisons. At the highest load, pooled DM confirmation with `late` was 99.12% and 99.13%. Only 9 of 12 smaller-group runs and 8 of 12 larger-group runs cleared 99%, compared with 9 of 12 in both controls. With 104 members, whole-group completion by the hour fell from 86.10% to 84.08%. Avoid a blanket rollout based on early reception alone.

## How the calendar works

The network has four medium-range hubs, four busy short-range towns and 16 other short-range sites. Each hub has two radios and a local Wi-Fi link. Each other site has one radio. All inter-site transport uses LoRa. The choices below are fixed schedules for these 28 radios.

| Schedule | What happens in each 10-second beat |
|---|---|
| `current` | The existing 28-radio plan collects from each outer site once, carries packets across the backbone, then distributes them. It also has extra backbone turns. |
| `split` | Run two sequences. Serve half the outer sites in each. Up to four feeder links operate simultaneously. |
| `dual` | Run both sequences for every outer site. Each hub can receive on both radios or transmit on both during a feeder turn. Up to eight feeder links operate simultaneously. |
| `late` | Use `dual` and hold the last existing hub downlink and its return slot until about 9.42 s, after the second distribution. |
| `reverse` | Use the same turns and client appointments as `dual`, with feeder directions exchanged. This isolates the ordering effect at equal scheduled capacity. Actual transmissions still depend on queues. |

The second radio starts by carrying queued traffic. Each subsequent pass collects posts on SF7, schedules six SF9 backbone turns and sends posts toward their destinations on SF7. A star collects toward its center first. A line or ring alternates sets of disjoint edges. A cell uses the next eligible downlink. A missed Wi-Fi staging cutoff, a busy queue, a lost packet or a sleeping listener can still cost a beat or more.

Four fixed templates cover the existing 18-beat cycle. Their offsets are relative to the end of control. They fit complete turns between existing appointments, leaving room for a downlink between passes and after the last distribution at the outer sites. Busy towns retain three feeder exchanges. The compiler preserves the count, duration and order of client appointments on each radio, including reservations for sensors and receipts. It checks endpoint conflicts, 30 ms guards, the 400 ms packet limit on backhaul and the 9.7 s schedule cutoff. These are model constraints. The new calendar shifts appointment times.

The experiment uses the [spare broadcast policy](../loracell-groups/findings.md) unless marked `base`. No group member sends a receipt. There are no new client messages, dynamic grants, route lookups per listener or per-recipient retry lists. Switching a deployed network to a new calendar and distributing it reliably are outside this test.

## What the numbers mean

- The 416 clients generate ranked, changing DM demand, 8,320 routine readings and 192 critical reports per hour, regional chat, weather and local groups. The regional post rate stays near 30 per hour as DM load changes. A 24-member group has 23 listeners. The website group has 104 members and 103 listeners.
- Each run lasts four hours. Score traffic from the middle two and count RF cost over all four. Pool raw counts before division. A DM is confirmed only when the recipient's receipt reaches the sender before the conversation closes, an hour after the opener. All planned replies remain in the denominator.
- Listener reach counts first reception, with missed posts included. Whole-group completion counts posts received by every intended listener. The same-beat deadline is the first beat boundary after publication. A post at 9.8 s has just 0.2 s left. The rolling deadline gives every post ten seconds. `path_upload_beat` starts the clock at the source tower and can include posts that waited a long time to upload.
- Each paired trial matches topology, membership, offered message trace and sensor counts. On-air events and loss draws can diverge with the schedule. Repeated listeners of a post share the uplink and parts of the route. They are correlated observations. Results are descriptive and cannot establish zero regression.
- The [Python simulation](../../tools/loracell_waves.py) uses existing link loss, periodic outages on weaker feeders, local Wi-Fi serialization and a rolling transmit budget of 1,800 s per board. It adds no link margin. Air totals sum transmit seconds across radios, including simultaneous transmissions. They exclude listening energy. Extra parallel turns require adequate channel separation and co-site isolation. The model checks radio occupancy but does not resolve adjacent-channel interference, receiver desensitization or RF conditions at a real site. See [verification limits](../loracell-simulator-verification.md).

## Reproduce the comparison

Use Python 3.11 from the repository root. These commands write independent files. The [guide](../simulator.md#coordinate-feeder-and-backbone-turns) has a small example.

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/waves.XXXXXXXX)
python3.11 -B tools/simulate.py waves "$out/main.csv" --summary "$out/summary.csv" \
  --paths "$out/paths.csv" --graphs star line ring --modes current dual late \
  --loads eighth half event plus --seeds 61305 61319 61330 61342 --workers 8
python3.11 -B tools/simulate.py waves "$out/validation.csv" --summary "$out/validation-summary.csv" \
  --paths "$out/validation-paths.csv" --graphs star line ring --modes current dual late \
  --loads eighth half --seeds 61343 61353 61356 61359 --workers 8
~~~

The [original trials](runs.csv) use the first four seeds. Additional comparisons use the same three graphs and those four seeds. Repeat the first command with fresh output names and the following selections.

| Question | Modes | Loads | Additional options |
|---|---|---|---|
| Split service or reverse the feeder directions | `split reverse` | `eighth half` | Default membership |
| Two members at each of 12 sites | `current dual late` | `eighth half` | `--members 24 --placement pairs` |
| Exactly 24 listeners | `current dual late` | `eighth half` | `--members 25` |
| No optional downlinks | `current dual` | `eighth` | `--policies base` |

The [validation trials](validation.csv) use the second four seeds. The [summary](summary.csv) distinguishes each set and combines the common light and medium cases. The [path ledger](paths.csv) restricts those same cases to routes using two feeders and at least one backbone hop. The 144 original trials replayed with that extra instrumentation matched all common counters and signatures. The replay adds no independent observations.

© 2026 Jonathan Yantis. Text and code MIT. Original simulation datasets CC BY 4.0.
