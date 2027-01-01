# LoRaCell 2G (TDMA) · Regional routing and roaming receipts

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

Offline QK-TDMA experiment by Jonathan Yantis. The [regional identity
proposal](loracell-peering.md) supplies the address format. This study
uses its **9-bit network prefix**, 15-bit home client number and existing
cell-local alias. It leaves the frozen v1 comparison and device targets
unchanged.

## Recommended operating point

Use **two radios per core hub and one per access site**. Start with one
visiting messaging client per quiet host cell. Permit a second when the
home operator and the host both have headroom. Give first downlinks for
resident messages and all endpoint receipts precedence over new visitor
DMs. Keep the scheduled sensor, alarm and receipt opportunities.

**Two visitors per hosting cell was the highest tested cap that cleared
99% roaming confirmation in every run of the 15-minute ring cut with this
policy.** It served 24 of 48 applicants, adding 288 planned DMs/h to
8,443.5 resident DMs/h. Ten of 9,216 visiting messages lacked confirmation.
Five were replies that never started, two missed the original upload,
two missed the receipt upload and one missed receipt reception. All
109 affected openers eventually obtained a receipt, 95 within three
minutes. Even at this load only 8.52% of visitor DMs arrived in ten seconds.

### How much visiting traffic to accept

The following rows use the 28-radio ring with the same traffic seeds and
the same 15-minute cut for open cases. The closed control has no visiting
traffic. Every open row uses resident-first downlinks and repairs failed
custody transfers. Counts are for admitted visitors.

| Visitors per host SR | Served / applicants | Visitor confirmations | Worst run | Runs above 99% | Visitor delivery in 60 s | Resident confirmation | Home resident delivery in 60 s |
|---|---:|---:|---:|---:|---:|---:|---:|
| Closed | — | — | — | — | — | 99.176% | 91.53% |
| One | 12 / 48 | 4,608 / 4,608 | 100% | 16 / 16 | 80.60% | 99.197% | 90.37% |
| Two | 24 / 48 | 9,206 / 9,216 (99.89%) | 99.31% | 16 / 16 | 78.85% | 99.165% | 89.18% |
| Four | 48 / 48 | 18,378 / 18,432 (99.71%) | 98.44% | 14 / 16 | 76.61% | 99.162% | 87.56% |

The two-seat policy covered 49.95% of all 48 applicants' hypothetical DM
demand. The other 24 remained outside the service pool. Four seats
covered all applicants but missed the per-run target twice. Caps are
service choices for this offered load. Neither a maximum client count
nor a guaranteed service level follows from these results.

**There is a resident cost.** With two seats, regional resident
confirmation moved by −0.011 percentage points and 60-second delivery by
−0.325 points. Confirmation was at least as high as the control in six
of 16 paired runs. The largest decline was 0.172 points. Residents and
visitors both passed in 13 runs, exactly the same 13 where residents passed
alone. Resident group reach stayed at 99.94%. Routine collection moved
from 98.286% to 98.245% and three-minute alarms from 99.967% to 99.919%.

| Operator | Resident DMs/h | Confirmation without guests | With two per host SR | Change in 60-second delivery |
|---|---:|---:|---:|---:|
| 17 | 4,225.3 | 98.516% | 98.539% | −0.06 pp |
| 263 | 2,158.5 | 99.873% | 99.852% | −0.03 pp |
| 511 | 1,209.2 | 99.680% | 99.687% | −0.35 pp |
| 34 | 850.5 | 99.974% | 99.794% | −2.36 pp |

Operator 17 carries half the ordinary resident workload and already misses
99% without guests. Operator 34 handles every visiting conversation.
That concentration makes the home site's latency a better admission signal
than the regional average. Check the home operator's work queue, overdue
receipts and local delivery times before offering another seat. Freeze new
offers when a path disappears. Keep existing proofs and conversations
eligible until expiry. Use the one-seat cap when protecting home latency
matters most. The experiment compares fixed caps. A controller that
switches between them remains to be tested.

### What changes when a link fails

For a direct and transit comparison, keep the **ordinary downlink order**
and admit one visitor per hosting cell. Each row has 4,608 visiting DMs,
and each cleared 99% in 16 of 16 runs on the dual-radio core. These
are separate trials from the resident-first cap comparison.

| Paths and outage | Visitor confirmation | Recipient got DM in 60 s | Opening proof in 180 s during test window |
|---|---:|---:|---:|
| Six direct links, healthy | 100% | 80.53% | 17 / 21 |
| Six links, 15-minute cut and repair | 99.93% | 80.34% | 18 / 21 |
| Ring with authorized transit, healthy | 99.96% | 80.64% | 50 / 56 |
| Ring, 15-minute cut and repair | 99.96% | 79.69% | 50 / 56 |
| Ring, 75-minute cut and repair | 100% | 79.41% | 50 / 56 |
| Ring, home isolated for 15 minutes | 99.98% | 77.86% | 10 / 81 |

The small opening cohorts vary by graph. They describe particular events.
The differences between healthy and repaired cases do not show that cuts
improve reliability.

At four visitors per cell, the larger outage cohort makes the timing cost
easier to see. The next comparison uses the same 220 conversations on
the two affected ring hosts. It keeps ordinary downlink order.

| 15-minute cut | First proof within 180 s | First proof by close | All visiting DMs confirmed |
|---|---:|---:|---:|
| Wait for repair | 25 / 220 (11.4%) | 220 / 220 | 99.65% |
| Switch new border arrivals | 187 / 220 (85.0%) | 219 / 220 | 99.70% |
| Also repair uncertain custody | 194 / 220 (88.2%) | 218 / 220 | 99.68% |

**Switch new arrivals promptly.** Copying uncertain transfers gained seven
timely opening receipts in this comparison. It created 132 copies across
the four-hour runs, all eventually recognized as duplicates. There was no
clear gain in eventual confirmation. Keep the extra step optional where
memory is tight. The two-seat result above includes it. Swapping it out
while keeping that exact priority policy needs another paired test.

With transit denied, 16 of 48 applicants lacked a route. Direct-only
service confirmed 99.80% for the other 32. With both home links lost
for 75 minutes, **zero of 345** openers in the first 15 minutes confirmed
by their deadline. Across the whole scored period, visitor confirmation
fell to 78.15%. Rejecting all new conversations through the withdrawal
and hold period cut that to 58.38%. Preserve buffered work when possible
and make the outage visible. No routing policy can produce an endpoint
receipt while every permitted return path is gone.

### Which optimizations earned their cost

* With two visitors, resident-first downlinks changed roaming confirmation
  from 99.82% and 15 passes to 99.89% and 16 passes. The home network
  still gave up 2.36 points of minute delivery, compared with 2.16 points
  under ordinary ordering. The measured benefit is small. The one-seat
  policy is the more conservative starting point.
* At four visitors, making fresh visitor DMs yield an entire feeder turn
  reduced their 60-second delivery from 76.96% to 59.47%. Resident
  confirmation also declined. Carrying a sealed DM in a receipt probe
  produced 15 passes at both two and four visitors. Neither alternative
  justified a new default.
* In the ordinary four-visitor repair case only two of 59 unconfirmed
  messages stalled on the route itself, including the receipt path.
  Another 34 never started, 13 missed an upload and 10 missed reception.
  Additional peer links alone cannot resolve those failures.
* The 24-radio reference with resident-first ordering and two visitors
  confirmed 99.88% for visitors. Moving to the 28-radio baseline raised
  their one-minute delivery from 67.77% to 78.85%. Joint passes increased
  from 11 to 13. The clearest gain was speed.

## Routing experiment

Each operator runs one MR hub, one busy SR town and four small SR cells.
There are 24 sites with 416 residents. **The regional baseline is 28 radios.**
Each core hub runs two boards. The primary handles access, feeders and
scheduled core turns. The second carries extra SF9 exchanges with other
equipped hubs. All 20 access sites still use one radio each. The 24-radio
reference uses one board per site and a different distribution of feeder
and backbone turns. Compare the complete layouts. The radio count alone
cannot explain a difference.

| Network | Role | Normal ring path to 34 | Authorized path after loss of 17–34 |
|---|---|---|---|
| 17 | Host, busiest resident area | 17 → 34 | 17 → 263 → 511 → 34 |
| 263 | Host needing transit | 263 → 17 → 34 | 263 → 511 → 34 |
| 511 | Host, second border into 34 | 511 → 34 | 511 → 34 |
| 34 | Home for the visitors | Reverse paths | Reverse paths |

The ring has four bidirectional links. The fully connected comparison
has six links sharing the same scheduled radio budget. Every host can
reach home directly there. If 17–34 fails, 17 uses 511. Paired controls
keep the same graph, access schedule, recovery policy and resident offers
with visiting service closed. The controls pay for the link status traffic.
These are four separate networks. Resident DMs crossing an administrative
boundary in the original workload are paired with another resident of the
originating network. This changes the baseline from the
[single-network study](loracell-recovery.md).

### Permission and identity

* A coordinated region has 512 prefix values, including the local operator.
  A 15-bit home ID with zero reserved gives 32,767 possible client names
  per operator. The 8-bit cell ID and 8-bit serving alias have local scope.
  Name capacity does not determine the number of simultaneous users.
  The full visiting identity takes three bytes. A local home ID takes two.
  Keep serving cell and lease generation separate. Use short mapped handles
  once the authenticated context is established. The experiment checks the
  visiting binding at the border. It assumes the handle and path selection
  fit in the existing 48-byte object.
* Permit only DMs between a visitor and home correspondents plus their
  matching endpoint receipts. Each participating operator must authorize
  the specific path in each direction. Direct peering grants no implied
  transit. No imported multicast, weather, priority, telemetry, or
  independent resident-to-resident traffic crosses an operator boundary.
* Provision a primary and one approved alternate per permitted route.
  The simulator uses explicit paths to represent those forwarding tables.
  No route discovery flood, learned third-party transit, global directory
  exchange, or per-prefix heartbeat is assumed. This tests a small set of
  active peers. It cannot establish performance at 512 active neighbors.
* This is established service after admission. Local discovery, independent
  PPS, credential validation and a fresh binding after a context change
  remain prerequisites. Setup, handoff, route advertisement, revocation,
  key exchange and restart costs are outside this run. See the separate
  [admission tests](loracell-peering.md#admission-stress-test).

### Traffic and deadlines

The [uneven workload](loracell-radio-comparison.md) averages 8,443.5 planned
resident DMs per hour. There are also 8,320 routine samples, 192 urgent
sensor reports and 192 urgent DMs per hour plus local group and weather
traffic. The main DM percentages cover the ordinary six-message dialogs.
Urgent DMs consume service without entering that denominator. Routine
sensor delivery counts collection, critical sensors have a three-minute
deadline, and group reach counts individual listeners by run end.

Only the twelve quieter host SR cells accept visitors. There are four
applicants per cell in the ordinary comparison and eight in the dense test.
Each admitted visitor adds two six-message conversations per hour, one
initiated from each side. At one, two or four visitors per cell the region
adds 144, 288 or 576 planned DMs/h. Traffic flows both ways even though
all visitors share a single home operator. The cap applies across all
peers combined. No resident seat is reassigned.

Each reply requires actual reception and 5–90 seconds of thinking time.
All six planned messages stay in the denominator if a conversation stalls.
Ten- and 60-second delivery measure recipient decode from message readiness.
Confirmation requires the sender to decode the recipient's bound proof
before one hour from the conversation opener. A successful gateway transfer
earns no confirmation credit. Unadmitted applicants have no simulated
traffic. The results also give their share of service assuming equal demand,
counting every unserved applicant as zero.

Each run covers four simulated hours, scoring conversations started in the
middle two. Sixteen traffic seeds are repeated across layouts and policies.
The two eight-seed sets are labeled `study` and `fresh` using the existing
busy-load cohorts. The same seeds were used during exploration. Neither
set is an independent field validation. Every case and radio layout covers
32 scored hours and 270,192 resident messages. A pass means **strictly
above 99%** using unrounded counts. A joint pass requires both populations
to clear the threshold in that run.

### Failures and recovery

Remove both directions of 17–34 for 15 minutes starting 75 minutes into
the scored interval. A longer test keeps it down for 75 minutes. Complete
isolation removes both links incident to 34 on the ring. Local feeders
and timing remain up. The routing model assumes the loss is known after
six 10-second beats and keeps the alternate for 12 beats after restoration.
It reserves the failed turns and allows at most one test transmission per
direction per minute after detection. It models no additional announcement
cost or false alarms. These are reaction-time assumptions.

| Policy | Behavior |
|---|---|
| Wait | Leave bounded custody queues on their ordinary paths. |
| Switch new | Select the backup for new border arrivals, including return receipts. Leave previously routed objects on their pinned path. |
| Repair | Also move waiting objects at the failed edge when the route changes. Send one copy of each unacknowledged custody object on the approved detour. Keep the original custody obligation. |
| Partition | No authorized alternate exists. Keep ordinary expiry and backpressure. |
| Suspend | During a long partition reject new visitor conversations from withdrawal through the stability interval. Count the rejected messages as failures. |

The repair step runs once at detection. Already pinned objects that reach
the broken edge later can still wait there. A detour may return through
the preceding hub once, with at most four border hops including progress
before repair. The original ID and deadline survive. A destination border
suppresses second copies before forwarding to the cell. A lost link ACK
cannot tell a sender whether its first transmission arrived.

The comparison also tests three ways to handle contention or loss without
allocating new airtime.

* In `protect`, a new visitor DM under 30 seconds old yields a feeder turn
  to other ready traffic, including receipts and sensor data. This can
  strand space in a partly filled parcel. It never delays a pending
  custody retry to let fresh data jump ahead.
* In `downlink-one`, `downlink-two` and `downlink-four`, a visiting DM
  takes its first downlink after ordinary resident data and receipts but
  before normal repeats. It can use an available turn immediately.
  Alarm priority and source uplinks stay unchanged.
* In `replay` and `replay-two`, a full-sized receipt inquiry can carry
  the original sealed message again. The serving tower accepts it only
  if the earlier upload was missing and it passes the existing bounded
  per-sender duplicate check. Compare these with `replay-closed` since
  residents use the same algorithm. The other ring rows use `closed`,
  and fully connected rows use `mesh-closed`.

The first-message outage measure follows conversations opened in the same
15-minute interval even in longer tests. It covers hosts 17 and 263 in the
ring, only 17 on the fully connected graph and all three hosts during full
isolation. Use the `first` columns for 17 alone across graphs. The `window`
and `exposed` columns follow all six planned messages of conversations
opened in that interval, including later replies. No opening-window measure
counts every packet already in flight at the cut.

### Radio and implementation limits

This reuses [feedback and recovery](loracell-recovery.md#what-changed),
10-second beats, 60-second full schedules, 30 ms guards, scheduled
half-duplex LoRa, independent PPS, the compact backhaul and the existing
50% modeled TX ceiling. The 216-byte limit includes a 24-byte envelope.
Four 48-byte objects fit. Even one extra byte per object can reduce that
to three. On-site Wi-Fi uses 3 ms per attempt, 0.1% modeled loss and up
to three attempts. There is no Internet path or intertower timing transfer.
Core loss is 3% outside forced cuts. Placement-dependent feeder loss,
periodic fades and unequal client reception remain enabled. The model
assumes adequate isolation of simultaneous scheduled links.

In this experiment two delivery jobs for the same message can tie in a
gap report. The first learned job is considered first. This removes a
dependency on Python object placement from the experiment. An earlier
exploratory sweep with unordered ties was excluded. Both operator and
regional counters now come from a single run.

The simulator uses globally unique serials as a stand-in for the authenticated
origin, session generation and message ID. The duplicate table has 4,096
entries per border and prunes expired records when full. Its high water
mark includes expired entries. The [HTV4 memory estimate](loracell-memory.md)
counts live records separately and sizes the queues, credentials and route
tables per board. The simulation does not measure ESP32-S3
memory use. The exact wire encoding, hardware behavior, clock
performance and radio coexistence remain unverified.

### Reading the result files

| Case | Meaning |
|---|---|
| `closed`, `mesh-closed`, `replay-closed` | No visiting traffic, with the corresponding scheduled links and recovery policy |
| `direct`, `transit`, `deny` | All direct, ring with permission, ring with direct service only |
| `wait`, `new`, `repair`, `mesh-fail` | 15-minute loss of 17–34 with the selected response. The last case repairs on the fully connected graph. |
| `single`, `two`, `dense` | Ring repair with one, two or eight visitors per host cell |
| `steady`, `partition`, `outage`, `suspend` | 75-minute single cut, 15-minute isolation, 75-minute isolation, 75-minute isolation with new starts blocked |
| `protect`, `replay`, `replay-two`, `downlink-…` | Feeder, sender and downlink alternatives on the ring with the 15-minute cut |
| Cases ending in `-one` | Repeat the named comparison with one visitor per hosting cell |

The default visitor load is four per hosting cell. A visitor always uses
the same home identity across caps. Counts named `host0`, `host1` and
`host2` represent visitors attached to 17, 263 and 511 respectively.
The separate operator tables track **resident** outcomes in each network.
For each resident dialog both participants belong to the same operator.
Group reach follows the listener. Sensor results follow the source.

`blocked` counts planned visitor messages that never start before close.
For started messages, `dm_source`, `dm_link` and `dm_receiver` locate
the last missing milestone in the upload, route to the destination cell,
or client reception. The same split applies to missing receipts. A route
failure can include time spent waiting in a queue. These are stages reached
by the deadline. Determining the underlying radio cause requires more evidence.

## Reproduce

The [simulator](../tools/loracell_routes.py) and
[report generator](../tools/loracell_routes_report.py) use Python 3.11
and repository modules. Run from the repository root. Reduce the worker
count on smaller systems. The report checks the complete case matrix,
offered-traffic hashes, failure accounting and paired controls.

```sh
python3.11 -B tools/loracell_routes.py --workers 12 --operator-file /tmp/ops.csv > /tmp/trials.csv
python3.11 -B tools/loracell_routes_report.py /tmp/trials.csv > /tmp/results.csv
python3.11 -B tools/loracell_routes_report.py /tmp/trials.csv --operators /tmp/ops.csv > /tmp/operators.csv
python3.11 -B -m unittest discover -s tools -p 'test_loracell*.py'
shasum -a 256 -c docs/qk-cell-v1.sha256
```

[Regional results](loracell-routes.csv) ·
[Regional trials](loracell-routes-seeds.csv) ·
[Operator results](loracell-routes-operators.csv) ·
[Operator trials](loracell-routes-operators-seeds.csv)

Percentages pool counts. Differences are percentage points relative to
the matching no-visitor control. The airtime columns sum transmitter time
across radios over all four hours and normalize to one hour. Parallel links
can overlap in wall time. Routing counts also cover all four hours.
Original code and documentation are MIT. The derived simulation datasets
are CC BY 4.0, Jonathan Yantis.
