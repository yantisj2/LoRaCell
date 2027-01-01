# Methods and replay

This is a local modeling study based on LoRaCell commit `b13bcbfaf640a0479f289dc98a7adb7c5a5493b3`. The integration includes the prior service-window study, its stable repair order and radio accounting hooks, and the native endpoint experiment. The five-second study adds the shared municipal arms, scoring, regressions and replay driver. See [the project guide](../simulator.md), [model verification](../loracell-simulator-verification.md) and [provenance](../../PROVENANCE.md). Original code and documentation are MIT. Original generated data are CC BY 4.0, Jonathan Yantis, 2026.

## Reproduce

Use the integrated sources in this branch. Use Python 3.11 with assertions enabled, C++17, pkg-config, libxml2, SQLite and OpenSSL development files. From that checkout's root, verify before replaying.

```sh
shasum -a 256 -c docs/five-second/SHA256SUMS
python3.11 -B -m unittest discover -s tools -p 'test_loracell_default5.py'
WORKERS=8 sh tools/loracell_default5_replay.sh
```

The script builds the native companion and runs 569 simulations in a new folder, then checks pairing and emits tables in that folder's results directory. The raw JSON contains aggregate counters, histograms and input signatures. Native runtime timing varies by host. The tables omit keys, endpoint databases, logs, binaries and development probes. The [reporter](../../tools/loracell_default5_report.py) can also regenerate the three CSVs from the original nine batch directories. The original project checks used make compare, make simulate, make check and make smoke.

## Populations and denominators

- Four two-radio hubs at sites 0–3, four one-radio towns at 4–7, and sixteen one-radio outer sites at 8–23. Hub backbone layouts are ring, star and line. The two six-person crews use sites 8 and 12, both on hub 0. The desk is wired to that hub. There is no extra service radio. This is a fixed-site, short-route case with changing demand and modeled RF loss.
- The primary comparison crosses all three graphs with seeds 61305, 61319, 61330 and 61342. Each trial runs 17:00–21:00 virtual time. Plans in 18:00–20:00 count toward the scores. Four extra ring seeds 61343, 61353, 61356 and 61359 check the selected profile and its TAK-off pair. Graphs and workloads reuse seeds. Run fractions describe this suite and are not independent field probabilities.
- Light, event and busy correspond to eighth, event and plus demand with 416 residents. Heavy sensors and mixed municipal add 52 sensor clients per outer site, for 1,248, on light and busy demand respectively. Routine sampling stays at 20 per client per hour. Every run offers 384 critical reports, 384 urgent messages and ordinary group traffic. TAK adds 12 field clients at unused positions selected in numerical order by estimated coverage. They do not replace residents.
- The study checks hashes for the ordinary conversation plans, sensor offers, alarm and urgent posts, group posts and scripted TAK traffic. It pairs by load, graph and seed. The published busy panel provides a DM trace hash plus counts for the other services. It is shown separately from the stable repair-order control.
- All ordinary planned turns count, including replies blocked before transmission. Delivery requires the intended recipient. A receipt must reach the original sender before one hour from the opener. Early receipts are measured within 60 seconds of each turn becoming ready. The outer metric covers intersite messages with an outer endpoint. Percentiles use the full planned denominator, rounded up to tenths of a second. Blank percentiles are unattained or inapplicable. Regional reach counts listeners within 60 seconds. Sensor collection uses strictly under 180 seconds and alarms use at most 180 seconds.
- Network TX is the sum of tower and client transmit-seconds across four elapsed hours divided by four, including the capacity observation period. Per-hour offer rates instead cover the two scored hours. TX is not single-channel utilization or energy use. In the residual arms use total_s_h or tx_delta_s_h for the full cost. The ordinary feeder and outer subcounters are recorded before the extra TAK suffix.

## Policy and controls

The outer calendar fits two SF7 opportunities in each direction inside a ten-second QK frame. Each holds up to 216 bytes with a 24-byte envelope and 30 ms guard. That is 720 opportunities per hour per direction, up to 48 compact records per minute on an empty link before retries and other work. The ten-second control provides 360. All new calendars retain the busy-town turns and 18 SF9 backbone turns per frame. The earlier schedule has different timing. Only the ten and five arms isolate cadence on the new calendar.

| Mode in the CSV | Role |
|---|---|
| stock | Rerun previous range4 schedule with stable repair order |
| ten, five | New calendar with ordinary retries and no TAK |
| priority | Five seconds with alarm parcels eligible for retry after five seconds if regular retries are not due, TAK off |
| admitted | Reserve an ordinary access wave for TAK and share custody, SF8 field access, 12 dB screen |
| spare | Use gaps and unused feeder space, SF7 field access, 12 dB screen |
| sparePlus | As above with 16 dB screen, burst priority and full dispatch |
| sparePlusLeads | Same, two leaders at dispatch from the beginning |
| sparePlusAuto | Proposed profile, 30 minutes observing free space, decision at 17:30 |
| sparePlusAutoAll | Same start time as proposed, force all dispatch tracks |
| sparePlusAutoblind | Suppress receipts at the sender as a negative control |

There are eight primary arms across five workloads and 12 graph/seed combinations (480). The two heavy workloads add fixed leaders and forced full (48). The extra ring pairs add 40. The suppressed-receipt control on busy ring 61305 delivered 264/264 addressed messages with zero confirmations. There were also exploratory runs outside the formal matrix. The 60 primary cases informed tuning. Only the extra ring runs extend beyond those seeds.

The candidate schedules two 64-byte field uplinks and one local broadcast of up to four objects every five seconds on each team site, while the hub serves the other lane. Two guarded uplinks take 130.784 ms and one guarded broadcast takes 126.832 ms in separate 132.976 ms gaps. Additional message turns fit ahead of existing access waves. The calendar checks for overlaps. Existing feeder work is selected first. A four-byte suffix header plus 48 bytes per optional record may use remaining space. An idle frame uses a 24-byte envelope. The model charges the longer airtime, uses the original loss outcome for an extended packet and a separate draw for standalone extra traffic. Ordinary custody is unchanged. Bounded queues hold 48 entries, replace older positions and allow one delayed repeat after at least five seconds. During check-ins and bursts a user can yield one scheduled position per 30 seconds. The missing update still affects freshness.

## Endpoint checks and interpretation

Each active trial uses 13 independent instances of the compiled C++ LC companion. The harness supplies scripted CoT XML, checks reconstructed events, and drives a simulated clock and RF. The companion handles authenticated compact records, message storage, duplicates, expiry and returned receipts. This is a controlled CoT subset. It does not exercise an Android device, the ATAK application or transmission hardware. The Python scheduler supplies link behavior. The 16 dB screen and spare-capacity thresholds are engineering assumptions.

Each scored trial offers 264 addressed turns including check-ins, status messages, six-turn conversations, HELP and CANCEL. It also offers 12 points for six recipients each and 5,760 positions. Messages and points expire after 180 seconds with up to eight and four attempts respectively. Fixes expire at 120 seconds. Leader sharing removes ten desk subscriptions, moving from 84 to 74 directed viewer pairs. Freshness integrates time with a current fix at each intended viewer. It includes gaps, missed fixes and the initial state at scoring start. Reduced sharing is a routing choice. The automatic case provisions the desk for both tiers in advance and does not test a change of keys or permissions.

Apply tests separately to each run before pooling.

- At least 95% of addressed turns confirmed by 60 seconds and 99% before 180 seconds.
- Every assigned track at least 95% fresh at an age limit of 60 seconds. At least 99% of all subscribed time with a fix under 120 seconds.
- At least 95% of intended point listeners reached by 60 seconds and at least 90% of points complete by expiry.
- Compared with priority on the same trace, no additional alarms missed by 180 seconds and at most one percentage point loss in early ordinary confirmations, regional listener reach and timely sensor collection. Count and histogram equality for the proposed pairs is also checked. The local legacy mesh criterion remains untested.
- In the tables, all_runs counts these four measured tests. joint_runs also requires at least 99% ordinary confirmations by close. The latter describes 70/80 selected trials. Neither count guarantees emergency performance.

The result assumes valid grant signaling, independent scheduled lanes and a feasible packet format. It does not model extra interference or receiver desensitization from overlapping radios, payload-dependent losses within an extended packet, live admission changes, mobile handovers, disconnected phones, reboots, a link cut or legacy gateway traffic. Existing selective retry channel reuse and mixed gateway ticket issues remain open. No published baseline or deployed setting was changed.
