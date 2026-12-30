# QK Cell messaging and roaming experiments

Offline model, 29 December 2026 · Jonathan Yantis · MIT · Derived CSV data CC BY 4.0

QK Cell is a proposed encrypted LoRa network for battery-powered sensors, short private messages and multicast subscriptions such as weather, alerts and group chat. Independently PPS-timed towers coordinate frequency-hopping transmissions. Short-range cells add capacity in buildings and at events, medium-range cells form an IP core, and long-range extensions connect sites through paired radios and a short BLE link. A stable home address lets the network forward traffic when a client changes serving towers. Sensors need no individual receipts. Multicast aims for reliable delivery to each subscribed tower and best-effort delivery to listeners. Optional private receipts require separate validation.

**Keep [v1](qk-cell-v1.md) frozen.** For a messaging-only SR cell, test early uplink feedback and selective repeats. For mixed service, shorten the open packet positions and protect sensor allocations. For mobility, let clients nominate a nearby cell and let the destination control admission. The [frame study](qk-reply.csv) and [roaming study](qk-roam-policy.csv) measure different things. There is no combined mobile packet-delivery result, coverage distance or firmware qualification here.

## How close to 90% in ten seconds?

The selected messaging rule reached **72.57%**, 17.43 percentage points short of 90%. The table pairs 16 populations of 96 clients per SR tower, 347,928 planned local posts in 57,988 conversations per policy. There are 1,800 planned messages per SR tower-hour. All clients monitor every beat. The [causal workload](qk-causal.md) counts replies after the preceding delivery and retains all six planned turns in the denominator when a conversation stalls. Each message has its own latency clock. Completion requires all six destination decodes within an hour of the opener, including human delays.

| Private messaging metric | Prior adaptive rule | Candidate with early feedback |
|---|---:|---:|
| Within ten seconds | 54.95% | 72.57% |
| Within a minute | 91.07% | 93.81% |
| All six individually within a minute | 60.36% | 72.28% |
| All six received within an hour | 99.248% | 99.277% |
| Planned posts received in that hour | 99.540% | 99.533% |
| Weak-recipient posts within ten seconds | 52.84% | 68.42% |
| Weak-recipient posts received in that hour | 98.57% | 98.69% |
| SR tower TX per busy hour | 211.1 s | 316.1 s |

The first eight populations screened the alternatives. In eight additional populations, 10 s delivery rose from 54.93% to 72.51% and six-turn completion from 99.25% to 99.32%. Eventual post delivery differed by less than 0.01 points pooled. These are descriptive simulations with shared traffic and fades. They cannot prove zero reliability loss. The first decode is distinct from a sender-verified receipt.

### Which changes helped?

| Messaging-only plan, original eight seeds | Within 10 s | All six within 60 s each | Complete in hour |
|---|---:|---:|---:|
| Frozen scheduler with causal workload | 49.94% | 51.87% | 99.30% |
| Prior adaptive rule, `tilt` | 54.98% | 60.20% | 99.25% |
| Offer up to three replies, `reply` | 53.91% | 51.09% | 99.30% |
| Reuse sensor row, `borrow` | 59.59% | 61.54% | 99.29% |
| Reservations plus reuse, `both` | 57.39% | 46.91% | 99.08% |
| Reuse and compact uplinks, `short` | 63.20% | 72.44% | 99.21% |
| Early feedback and repeats, `protect` | 72.63% | 72.23% | 99.24% |
| Diagnostic with full sender knowledge, `ideal` | 85.32% | 79.85% | 99.21% |

* A tower advertises one reserved SF8 seat in each of the next beat's three windows for up to three recent private addressees when there are no existing leases. It has no knowledge of reception or the next human response. Only 18.78% of offers were claimed. An owner can use the opportunity for other pending traffic, so even this fraction overstates use for intended replies. A single invitation and a three-beat lookback also performed poorly. The latter extends eligibility and grants authority one beat at a time.
* The sensor-free plan reuses the SR row on 16 of 18 beats. A typical compact row is 458.48 ms. A full-schedule data row is 421.55 ms. The schedule leaves at least 28 ms for BLE staging and 100 ms for IP, keeps both relay cycles and closes by 9.7 s. The ordinary loan adds four SF7 positions. Shortening uplinks from 112 to 72 bytes retains a single sealed message plus feedback and gives up multiple messages per uplink. It also disables the leased pipeline in that frame.
* The early-feedback frame spends some of that time on up to two 100-byte signed SF7 winner maps after the first two windows, plus 90 ms each for processing and turnaround. The maps replace some available uplink capacity. A failed sender that decodes its absence may retry at the next window on a different center under its current authorization. A missing map gives no early retry. Normal next-beat reconciliation inherits v1's idealizations. The maps average about 35 TX seconds per SR hour. The protected version uses the existing delayed-copy policy below 6 dB estimated margin, offers a second prompt copy to stronger active receivers and preserves cold paging. Fresh attempts use the earliest window. Strong senders favor SF7. Two failures push a client to SF8.
* The [simulator](../tools/qk_reply.py) charges new map airtime, preserves the 30 ms data guard and checks the site TX, packet burst, relay ordering and grant-size budgets. The two extra current-map bytes cover the proposed expanded bitmap and vacancy signaling. Existing lease fields can name invited seats in unleased beats. Under extreme selector pressure older address history can be shortened. Serialization, cryptographic execution time, RF isolation and a complete per-center dwell audit for the added transmissions remain unverified. No additional link gain is used.
* The diagnostic assigns positions using every client's current queue. It still has finite positions, timing and grant losses, RF loss and shared fallback. This is a reference for isolating contention. It is not a physical upper bound. The inherited access, downlink and control loss assumptions are 10%, 6% and 5% before additional modeled impairments. The weak cohort misses six consecutive grants every 30 minutes in the main cases.

### Mixed traffic and overload

At the same 1,800 planned private posts per SR-hour in the mixed fixture, approximately 90% stay local. The MR and LR sites keep 144 and 54 planned posts/h. All 1,296 devices still generate 20 readings/h. Only vacant, unadmitted positions in the seven ordinary SR primary positions can be borrowed for SF5 by clients with at least 14 dB estimated margin. Reserved owners, recovery and management are preserved. Average known vacant airtime was 27.55 s/h in mixed service, compared with 145.24 s/h in the sensor-free frame. These are available intervals including guards.

| Mixed service, eight seeds | Prior adaptive | Compact positions with safe loans |
|---|---:|---:|
| Local private posts within 10 s | 51.53% | 55.23% |
| All six within 60 s each | 56.48% | 65.33% |
| Complete in hour | 99.10% | 99.10% |
| Readings received at core | 98.14% | 98.20% |
| Weak readings before next sample | 71.98% | 72.08% |
| Regional multicast listener delivery | 99.41% | 99.32% |
| Intersite private conversation completion | 97.67% | 97.78% |

The fast feedback candidate lost reliability in mixed service, with 60.83% inside 10 s and 95.77% conversation completion. With pure messaging and normal 30 s standby, results were 65.19% and 98.83%, compared with 50.04% and 99.18% for the prior adaptive plan. Use separate service profiles. In the four-seed messaging stress check at 2,100/h, `protect` dropped to 80.40% completion versus 99.10% for `tilt`. The retry policy needs congestion control before deployment.

The `metered` experiment withholds a prompt repeat when the tower has scheduled work waiting or the post is already late. The client attempts an early retry only while its queued post could still make 10 s. In the mixed case, it reached 60.41% within 10 s and 99.12% completion, but all six one-minute deadlines fell to 53.89% and regional listener delivery was 99.26%. At 2,100/h pure messaging, completion fell to 78.88%. Keep the simpler mixed frame when protecting entire conversations. Do not extrapolate the faster candidate beyond its tested workload.

## Who decides when a client moves?

The client chooses a candidate from locally discovered neighbors. The tower advertises available capacity and controls entry. Treat a change as a new authenticated admission. Have the destination notify the home service, stage a fresh local ID and forward pending traffic using the stable home address. Keep the previous binding while waiting. Require a confirmed, higher binding generation, independent timing eligibility and the new context before ordinary TX changes towers. No simultaneous authority, clock sharing or implicit credential transfer is assumed. If the home cannot authorize the move, wait. This study covers moves within a region.

[The admission model](../tools/qk_roam_policy.py) extends [the original two-cell crossing test](qk-cell.md#roaming-and-routing). Signal offsets, hysteresis and persistence follow the principles of [3GPP event A3](https://www.etsi.org/deliver/etsi_ts/138300_138399/138331/16.09.00_60/ts_138331v160900p.pdf#page=155) and [higher-priority cell reselection](https://www.etsi.org/deliver/etsi_ts/138500_138599/13852301/16.10.00_60/ts_13852301v161000p.pdf#page=166). All numeric thresholds are experiments.

1. In the `ticket` rule, a mobile MR or LR client samples an SR neighbor every 30 s. Require two qualifying observations with at least 8 dB estimated SR margin and no more than 3 dB disadvantage to home. Compare margins against the applicable radio profile. A stronger home can remain preferable. Increase sampling to every beat while waiting or leaving weak SR coverage. Return when SR falls below 5 dB and home has at least 4 dB. Apply a 90 s minimum dwell unless serving margin falls below 3 dB.
2. The destination announces holds for full seats, overload, unavailable home service or an unexpired entry interval. Wait a randomized one to four beats on a hold. After a failed attempt, wait one to five. On a collision, halve the broadcast probability of attempting access, down to 1/32. Double it after two empty available opportunities. Freeze the probability during a hold. A pace limit by itself allowed hundreds of collisions an hour at a crowded entrance.
3. Allow at most one admission start per target per beat. Test 10, 30 and 60 s spacing on incoming SR admissions. Reserve an exclusive return request in rotation for clients already away from each home tower. A roster entry preserves a return seat, never an active old lease. The `queue` control uses the next home primary to nominate a move instead, sometimes adding nearly three minutes before the first attempt. This control approximates a home intent by charging a separate 48-byte request on the home PHY. It assumes a scheduled position is available.
4. Test a 112-seat SR ceiling with 96 residents. Keep sixteen spare places beyond this ceiling for future admission policy under the 128-position layout. No live visitor should displace an existing sensor. The test retains home seats, so offload measures time moved away from a home radio and does not imply the same number of new subscribers can join there.

### What the simulated arrivals show

Each case covers six MR–LR–SR branches, eight seeds, four hours per seed, two visits per mover and 192 branch-hours. Staggered arrivals use 12 MR and six LR clients per branch. The crowd uses 24 MR and 12 LR clients arriving within a minute. Each moves through a three-minute transition with correlated fading and noisy observations. No measured geographic track or radius is implied. By default three branches use IP control paths and three use scheduled RF relays with short BLE handoffs. The six standalone MR hubs have no simulated handovers.

| Same-region policy | Requests per branch-hour | Moves per branch-hour | Reversals within 3 min per branch-hour | Eligible time served on SR | Visits reaching SR within 120 s |
|---|---:|---:|---:|---:|---:|
| Staggered, strongest now | 145.4 | 70.6 | 35.44 | 70.3% | 75.5% |
| Staggered, neutral 6 dB lead twice | 21.2 | 15.0 | 0.09 | 68.3% | 34.8% |
| Staggered, ticket, 30 s spacing | 27.4 | 18.8 | 0.20 | 92.3% | 71.4% |
| Staggered, ticket, 10 s spacing | 26.6 | 18.7 | 0.17 | 93.3% | 77.0% |
| Crowd, ticket, 30 s spacing | 42.7 | 16.3 | 0.05 | 36.4% | 7.4% |
| Crowd, ticket, 10 s spacing | 42.6 | 16.3 | 0.06 | 39.7% | 11.7% |
| Crowd, home nomination, 30 s spacing | 24.2 | 16.5 | 0.07 | 38.4% | 8.9% |

Eligible time counts client-beats with actual SR margin at least 8 dB. The 30 s ticket moved 92.18% of such MR time and 92.68% of LR time in the staggered case. It reached 1,726 of 1,728 visits overall. Control traffic consumed an estimated 4.41 access TX seconds and 2.71 trunk TX seconds per branch-hour. Scanning added 11.52 receive seconds per mobile client-hour. A single simulated cutover beat per success represents 0.29% of mobile time. Serving margin was below zero for 0.76% of mobile time versus 0.13% with strongest-now selection. Delaying returns can cost coverage. Prioritize earlier exit from a fading SR before treating this as seamless mobility.

At crowded entrances only 45.08% of visits ever reached SR with 30 s pacing. The 95th percentile wait for successful entries was 930 s after a qualifying request decision. Clients waiting for seats remain on home service when it is usable. Increasing the cap from 104 to 112 to 120 raised eligible time on SR from 20.5% to 36.4% to 47.1% but increased return pressure. A simulated chat hold cut this fraction to 14.3% at 112 seats. A ten-minute home outage reduced it to 26.1%. Prefer one admission per beat when healthy, backed by eligibility checks, a seat cap, randomized contention and a load hold. Slowing every entry to once a minute increased the crowd wait to 1,290 s at p95.

### Control and capacity limits

The model budgets one request opportunity and one staged completion per role per beat. A request uses 48 bytes, an admission response 64 and a confirmation 32. Contending requests can collide. Request and confirmation loss are each 10%, response loss 6% and missed scans 5%, plus insufficient margin. The RF path to home uses one or two relay legs each way with 5% loss per leg and four chances per leg. The IP case uses no RF trunk time. Both assume successful staging within a beat. Retries add two beats. The branch control totals count transmitted packets including collisions. They exclude silent reservations, processing, discovery outside known neighbor windows, ordinary payloads and routing backlog. Binding commit is atomic in the model. The state machine does not test a lost commit, duplicate forwarding or packet delivery during motion.

Permanently withholding one open SF7 position every beat for entry reduced messaging completion in the `prompt` case from 99.17% to 98.78%. Withholding one every third beat yielded 98.96%. This is an isolated opportunity-cost check, excluding response and confirmation traffic. Test access through scheduled home nominations or short advertised join periods before dedicating a permanent slot. A fully combined scheduler and roaming trial is still needed.

## Reproduction

Run from the repository root with Python 3. The frame CSV pools counts over the listed seeds, with the eight additional seeds in separate rows. There are 492 four-hour trials in 78 rows. In `busy`, the rate includes outbound traffic and the latency columns cover local SR conversations. Sensor and group counts cover four hours. Service and local cohorts use the middle two hours. The roaming CSV has 56 settings. Entry delay percentiles count successful SR entries from the most recent sustained eligibility decision. The visit percentages include missed admissions.

```sh
shasum -a 256 -c docs/qk-cell-v1.sha256
out=$(mktemp -d)
python3 -B tools/qk_reply.py --study --workers 6 --save "$out/runs" > "$out/frame.csv"
python3 -B tools/qk_roam_policy.py --study --workers 6 > "$out/roam.csv"
tr -d '\r' < "$out/frame.csv" | cmp - docs/qk-reply.csv
tr -d '\r' < "$out/roam.csv" | cmp - docs/qk-roam-policy.csv
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
```

For a quick trial, omit `--study` and select a workload.

```sh
python3 -B tools/qk_reply.py --work awake busy --plans tilt reply borrow both short protect --seeds 1710 --workers 4
python3 -B tools/qk_roam_policy.py --case crowd --policy ticket queue --cap 112 --pace 1 --seeds 1710
```
