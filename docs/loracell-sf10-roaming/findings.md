# Shared SF10 for roaming clients who miss the schedule

**The 99% target still fails for conversations opened after a missed assignment.** That subset confirmed 1,741 of 1,794 turns (97.05%). At two minutes between crossings, the fixed SF10 plan confirmed 8,899 of 8,976 weak-client DMs (99.14%). The previous policy confirmed 8,874 (98.86%) across all weak turns. Only 41 of 48 runs met 99% for weak travelers and residents together. The three cohorts reached 99.63%, 98.33% and 99.47% respectively. Group delivery slowed slightly and recovery of timing from the second packet remains an assumption.

[Simulator](../../tools/loracell_roam_sf10.py) · [Summary](summary.csv) · [Paired differences](paired.csv) · [Speed sweep](speeds.csv) · [Per-seed counts](seeds.csv) · [Missed schedule replay](audit.csv)

## What happens after a missed schedule?

The trial assumes a previously admitted client knows when and where to listen for a recovery assignment on the target's hop sequence. The tower sends one authenticated 40-byte SF10 assignment whenever it has a scheduled handoff, including when the ordinary grant succeeds. Every primary contact in the fixed plan uses SF10. Both ends know the modulation before either packet arrives. If the terminal misses both assignments, it stays silent. The tower still transmits its scheduled activation. It paid for 3,793 such unheard transmissions in the two-minute fixed plan.

The optional second turn rotates among attached visitors whose estimated margin is under 6 dB or whose admission stalled for at least 50 seconds. The tower can send a queued copy of a DM or receipt, or permit one uplink. It keeps at most four candidates per visitor for up to 120 seconds, bounded by packet expiry and attachment. A new endpoint receipt still needs its own successful return path. The [home authorization and receipt journal](../loracell-roam-proof/findings.md) stay in effect.

In the [48-run diagnostic replay](audit.csv), weak travelers missed the ordinary schedule on 20,553 of 108,147 target contact attempts. The SF10 announcement recovered 10,760 (52.35%) immediately. Of those, 4,993 needed the timestamp assumption. When the first contact in a visit missed the schedule, 5,050 of 5,857 visits (86.22%) still activated before departure.

**Conversations already affected by a miss are harder.** When the opener followed a missed ordinary assignment on that visit, 1,741 of 1,794 planned turns got a receipt (97.05%). Only 72.30% got one within 180 seconds. This subset selects difficult links. It includes successful recovery of the missed assignment, uses no future misses to select conversations, and counts all replies under the opener. For comparison, the remaining 7,182 turns reached 99.67%. Two scenarios accounted for 41 of the 53 misses in the affected subset.

## Two minutes between crossings

The baseline already uses SF10 for weak or delayed requests and activations after a normal grant. The clocked variant requires the usual timing check. The fixed variant lets a successfully decoded, timestamped repeat restore timing for this appointment only. Forced outages still block it. Normal service never inherits that timing decision. Timing recovery requires a receiver able to locate the assignment with coarse holdover and safely synchronize before transmitting. A packet decode alone cannot establish the required precision.

| Metric | Prior policy | SF10 with current clock required | SF10 with timing recovery |
|---|---:|---:|---:|
| Weak DMs confirmed | 98.86% | 98.98% | 99.14% |
| Weak DMs confirmed within 180 s | 76.62% | 78.48% | 79.49% |
| Weak visits activated before departure | 90.96% | 91.92% | 93.50% |
| Weak client beats outside interruption or admission | 54.46% | 56.05% | 57.31% |
| All visitor confirmations | 99.52% | 99.52% | 99.62% |
| Resident confirmations | 99.59% | 99.61% | 99.61% |
| Critical readings by 180 s, out of 18,432 | 18,423 | 18,422 | 18,425 |
| Routine readings | 98.46% | 98.44% | 98.48% |
| Group listener reach | 99.72% | 99.78% | 99.64% |
| Group listener reach by 60 s | 88.33% | 87.93% | 87.79% |

The fixed variant gained 122 confirmations out of 667,422 resident turns, two critical reports and 87 routine readings out of 675,840. It lost 44 eventual and 328 timely receptions out of 60,459 group listener opportunities. The paired 95% interval for the weak DM gain was −0.03 to +0.60 percentage points. For group delivery within 60 seconds it was −1.32 to +0.25 points. The results leave meaningful uncertainty about both the gain and the cost. There was no predeclared acceptable loss.

Seed 81504 accounted for 33 of the fixed plan's 77 missing weak receipts. In that run the plan confirmed 207 of 240 weak turns (86.25%), up from 201. Across all 48 runs the fixed plan activated 41,963 of 44,880 weak visits. A traveler can finish a conversation after leaving a cell where activation failed. The time outside admission or interruption is an opportunity to use the network, with packet loss and queues still to follow.

## Speed and cell selection

Use the distance traveled between **required serving-cell changes**. A vehicle passing many small cells while staying attached to one larger cell may travel much farther between changes. At constant speed the equivalent km/h is 3.6 times that distance in metres divided by seconds between changes. The table uses 1 km to make scaling explicit. All radio service here uses the same simulated SR access profile.

| Seconds per visit | km/h at 1 km | Weak receipts | By 180 s | Weak visits activated | Beats outside interruption or admission | Runs with both ≥99% |
|---:|---:|---:|---:|---:|---:|---:|
| 60 | 60 | 92.02% | 42.51% | 56.82% | 22.02% | 0/48 |
| 90 | 40 | 99.12% | 70.78% | 83.94% | 43.06% | 0/48 |
| 100 | 36 | 99.23% | 75.09% | 88.03% | 49.56% | 0/48 |
| 120 | 30 | 99.14% | 79.49% | 93.50% | 57.31% | 0/48 |
| 150 | 24 | 99.38% | 83.11% | 97.20% | 65.64% | 0/48 |
| 180 | 20 | 99.35% | 84.77% | 98.43% | 71.44% | 16/48 |
| 240 | 15 | 99.53% | 86.00% | 99.22% | 78.40% | 39/48 |
| 300 | 12 | 99.44% | 86.93% | 99.46% | 82.94% | 38/48 |

Both in this table means 99% weak receipts and 99% of weak visits activated before departure in the same run. The shortest tested interval meeting both on pooled totals at that and every slower crossing rate was 240 seconds. This maps to 15 km/h per kilometre of effective spacing. At 90 km/h it would require 6 km between mandatory changes at that interval, with comparable overlap, load and RF conditions. At 240 seconds the 95% intervals span 98.86–99.93% for confirmation and 98.78–99.51% for activation. No tested speed cleared both 99% thresholds at the lower end of those intervals. This is a planning conversion. See [the uncertainty intervals](speeds.csv) before using a threshold.

The route model caps dual coverage at the smaller of 10% of a visit and 12 seconds. The prior cell can serve only whole 10-second beats inside that overlap. At 90 seconds that leaves no complete beat. At 100 seconds it leaves one. The step is partly a scheduler effect. A stop still open at the end of the simulation counts as unsuccessful. No attempt is postponed to make a handoff look successful.

For fast clients, prefer the broader serving cell while it remains usable. Require a worthwhile predicted stay before moving to a small cell. Preauthorize a likely next target and retain pending receipts through home. The speed sweep tests forced crossings, so it gives no performance credit for skipping small cells. A multi-cell route can have short dead zones even if its average spacing looks adequate.

The [mobility evidence](../loracell-mobility/mobility-evidence.md) motivates the distance conversion. Published [LoRaWAN vehicle tests](https://www.mdpi.com/1424-8220/24/6/1801) measured reception at 50–110 km/h on a straight road. They used a different link profile and did not validate this handoff. Our simulator varies crossing intervals with fixed client link budgets. It does not calculate Doppler, highway antenna patterns, changing path loss against each tower, clock accuracy or actual overlap from a mapped road.

## Cost and comparison controls

A 724.640 ms SR window fits 160.256 ms of assignment, two frames of up to 233.984 ms each and three 30 ms guards. This leaves 6.416 ms. The [airtime function](../../tools/qk_cell.py) uses 500 kHz, coding rate 4/6, preamble 12, explicit header and CRC. The three transmissions require separate scheduled hops. Each is shorter than 400 ms. This calculation does not verify channel reuse, interference, legal operation or physical switching times.

At two-minute intervals, the fixed plan used 309,271 existing handoff windows versus 333,020 originally, freeing about 90 seconds of reserved time per network hour. It filled part of those windows with 2,369 uplinks and 13,040 downlinks. Tower TX across 28 radios rose from 8,447 to 8,778 seconds per network hour, including 258 seconds of repeat announcements. Uplink airtime for primary handoff exchanges rose from 85 to 171 seconds across all visitors per network hour. The busiest site reached 1,110 seconds in the simulator's rolling budget of 1,800. The separate timing carrier, client receive energy and real RF coexistence are outside this accounting.

The other five experimental arms retain a grant-dependent choice of modulation and omit unheard activation transmissions. A single receiver lacks that information before the slot, so those runs are sensitivities. The grant-only repeat reached 98.86% and the timestamped repeat 99.24%. Including a shared data turn raised these to 99.04% and 99.36% respectively. Taking an extra ordinary window every third beat when eligible reached 99.50%, reduced 60-second group reach to 86.86% and lost three more alarms than the baseline. Keep ordinary windows available for normal traffic.

## Simulator keys

The CSV labels identify experimental policies. `base` is the earlier rotating admission policy. `clocked` and `fixed` are the prearranged SF10 variants without and with one-slot timing recovery. The exploratory arms are `grant` and `sync` for repeats alone, `locked` and `share` for repeats with a data opportunity, and `third` for the extra window. `weak_pass` counts runs reaching 99% weak receipts. `joint_pass` also requires 99% of resident receipts. `service_pass` instead pairs weak receipts with weak activations. The availability column counts beats outside admission and interruption, including idle time.

## Experiment and reproduction

There are 1,056 four-hour runs. Eight policies at two minutes and two of those policies at seven other intervals each use 48 matched scenarios. Another 48 diagnostic replays must reproduce the fixed two-minute rows field for field. The previous 48 two-minute controls matched on every shared field except the experiment label. The four-minute exploratory sweep stopped when a new counter changed the CSV columns. The remaining 24 seeds were run with the original schema. Only fixed-SF arms charge unheard activations. The report checks the exact set, trace hashes, planned denominators, activation accounting and airtime for every policy and interval.

Four two-radio hubs form a healthy LoRa ring. Four towns and 16 home sites each use a single radio. The fixture includes two regions, 36 home prefixes, 352 residents, and two visitors each at 12 SR sites with staggered travel around triplets. The workload averages 7,240 ordinary DM turns per hour including 288 involving travelers, plus routine readings, critical reports, priority DMs and resident multicast. Visitors have DM and receipt privileges. The serving network has existing authorization context and a scheduled arrival opportunity. The fixture preassigns ordinary resident destinations. It charges for packet forwarding but does not exercise a distributed home directory, resident lookup failures or stale internal mappings. Unknown arrivals, contention for initial discovery, correlated tower outages and alternative radio placement need separate tests.

The middle two hours select conversations by opener. All six planned turns count, including replies blocked by a prior loss. Confirmation requires the recipient's receipt at the sender before one hour from the opener. The 180-second DM deadline runs from each turn's generation and still requires eventual confirmation. Group scores count distinct resident listeners. Alarm delivery requires arrival before the 180-second expiry. Handoffs and airtime cover all four hours. Weak means the initial minimum of uplink and schedule margin was below 6 dB, fixed before policy changes. There are 374 weak visitor instances across the 48 scenarios. The simulator applies the same underlying terminal disadvantage across visits with slow shadowing and separate fast noise for a repeat. It adds no RF gain.

The three groups of 16 seeds use the [operator fixture](../../tools/loracell_operator.py), 81500–81515 and 82600–82615. The last group retains its historical holdout label and has already been examined. The [report](../../tools/loracell_roam_sf10_report.py) pools counts and resamples entire scenarios within each cohort 5,000 times for descriptive 95% percentile intervals. Workload traces are paired. Different packet schedules can consume different loss draws. Intervals capture run variation within this model and exclude systematic model error.

Run from the repository root using Python 3.11. Use a fresh directory. The [missed-grant audit](../../tools/loracell_roam_sf10_audit.py) replays the fixed case without changing service.

~~~bash
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/roam-sf10.XXXXXXXX)
python3.11 -B tools/loracell_roam_sf10.py "$out/two.csv" --workers 8
python3.11 -B tools/loracell_roam_sf10.py "$out/pace.csv" --plans share fixed --beats 6 9 10 15 18 24 30 --workers 8
python3.11 -B tools/loracell_roam_sf10_report.py "$out/results" "$out/two.csv" "$out/pace.csv"
python3.11 -B tools/loracell_roam_sf10_audit.py "$out/results/audit.csv" "$out/two.csv" --workers 4
python3.11 -B -m unittest discover -s tools -p 'test_loracell_roam_sf10.py'
~~~

Original study and code © 2026 Jonathan Yantis, MIT. Simulation data © 2026 Jonathan Yantis, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Offline packet simulation only. No controller build, deployed configuration or hardware changes.
