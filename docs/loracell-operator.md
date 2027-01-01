# LoRaCell 2G (TDMA) · Roaming, sponsored networks and home extenders

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

Offline QK-TDMA experiments by Jonathan Yantis. [Results](loracell-operator.csv) ·
[Trials](loracell-operator-seeds.csv) · [Simulator](../tools/loracell_operator.py) ·
[Addressing](loracell-interregion.md) · [Earlier ring experiment](loracell-routes.md)

**Use a parent-network cell for a household and a sponsored prefix for
an independently run network.** At about 7,267 planned DMs/h, residents
and travelers together confirmed 463,502 of 465,060 messages (99.665%).
The network passed 99% in 32/32 trials. Travelers alone passed in 28/32.
These are simulation results with an hour to finish a conversation.
A 99% floor for every group in every run remains open.

## What a household should install

Start with **one authorized, PPS-backed SR radio under an existing network**.
It has a local cell ID, one scheduled LoRa feeder to a parent and no transit
role. Three or four devices keep their normal home addresses. A DM between
two users on this extender goes up to the radio and back down with a real
endpoint receipt. Only traffic that needs a different site uses the feeder.
Keep groups and sensors within their sponsoring service by default.

Use an independent prefix when a group needs a distinct enrollment authority
or its own peering policy. An operator can run several networks and sponsor
smaller ones through the same gateway. A prefix is a namespace. It grants
no airtime, transit, routing advertisement rights or automatic permission
to roam.

### One radio at home

These separate runs keep 48 residents at each core and 24 at each town.
The same 16 single-radio sites serve smaller households. The two-device
case gives each site its own sponsored network. Three- and four-device
sites share their parent network. Traffic is uneven and includes about
8,440 ordinary DMs/h network-wide. No visitors are present in these rows.

| Residents per extender | DMs involving an extender confirmed | Same-extender DMs confirmed | Same-extender delivery in 10 s / 60 s | TX per extender per hour |
|---|---:|---:|---:|---:|
| 2 | 99.70% | 17,317/17,352 (99.80%) | 79.36% / 97.91% | 166.0 s |
| 3 | 99.70% | 17,397/17,442 (99.74%) | 82.23% / 97.91% | 170.3 s |
| 4 | 99.45% | 17,235/17,340 (99.39%) | 81.72% / 97.21% | 166.5 s |

These are standard SR cells in the simulator. The four-device average
includes 71.14 seconds of grants, 2.06 of paging and 52.02 of other
management per hour. Together those use about **75% of the extender's
transmit time** before counting feeder status. A smaller idle control
schedule is worth testing. No such savings are credited here. A household
still needs a qualified parent link, an authorized cell schedule and PPS.
The experiment addresses coverage behind a single repeater. It does not
establish how many more simultaneous repeaters can share the same channels.

## Regional service

The operator runs networks 5/34, 5/17 and 5/263. Network 8/17 is a peer
in another region. The ring connects them in that order. A visitor from
5/34 keeps the same **region, home network and client number** while moving
among the other three networks. The duplicate network number 17 is deliberate.
The [8/9/15 layout](loracell-interregion.md) preserves short home dialing.
The lookup at the home hub changes with the serving cell. Other operators
need no route per handset.

The principal trial has four dual-radio MR core sites, four busy SR towns
and 16 single-radio SR extenders. Each of the 24 sites has its own timing
source. The 28 radios use scheduled LoRa between sites and the existing
short local Wi-Fi model inside each dual-radio tower. There is no WAN.
Each extender hosts two sponsored networks of two residents each. Four
hubs serve 48 residents each, four towns serve 24 each and the 16 extenders
serve four each. That gives 352 residents. Another 24 travelers circulate
through 12 of the extenders. The two visitors per site are a starting
distribution. Arrivals can temporarily overlap. Extenders also run separately
with only two, three or four local devices and no visitors.

### Operating point

The table pools 16 seeds per row. Each row includes a 15-minute failure
on the direct link to region 8. The last column counts seeds in which
**both** populations exceeded 99% separately. It is stricter than pooling
the entire network.

| Case | Planned ordinary DMs/h including visitors | Residents confirmed | Visitors confirmed | Combined | Both above 99% |
|---|---:|---:|---:|---:|---:|
| compact-light | 5,897 | 99.79% | 99.91% | 99.79% | 15/16 |
| compact-room | 7,281 | 99.64% | 99.85% | 99.65% | 15/16 |
| compact | 8,732 | 99.32% | 99.72% | 99.33% | 11/16 |
| mix, 64 hub residents and 120 s of overlap | 8,706 | 99.34% | 99.50% | 99.35% | 12/16 |

With the three-minute history in compact-room at 7,281 DMs/h, 232,185 of 233,004 planned messages were confirmed.
All 16 pooled runs exceeded 99%, with a minimum of 99.18%. Visitors
confirmed 9,202 of 9,216 and completed 99.54% of six-message conversations
with every receipt. The lowest visitor run had 570 of 576 confirmations
(98.96%). One missed opening can cost all six messages. On the busiest
origin network, residents averaged 99.46%. Across the ring, 2,352 resident
DMs/h crossed a backbone link and 288 DMs/h involved visitors.
Visitor delivery reached 9.19% in ten seconds and 80.15% in a minute.
93.39% had a receipt within three minutes. The confirmation headline uses
the longer deadline below.

The same case reached 99.84% of intended resident group listeners, collected
98.45% of routine readings and received 99.93% of alarms before their
three-minute deadline. These metrics measure different events. Sensors and
group listeners never generate DM receipts.

### Recommended history and the independent check

The preceding rows replay up to three minutes of inbound DMs and receipts.
In seed 61393 an opening DM reached the tower but the client missed it.
The handoff about 470 seconds after the opener came too late. That loss
also blocked five replies. Enabling sender retry kept the same failure.
Extending everything to five minutes still left one visitor run below 99%.

Keep the **same eight records**, with a longer eligibility period only for
inbound DMs lacking an observed return receipt at the home anchor. At a move,
replay recent records for 180 seconds as before. Also replay unresolved DMs
up to 900 seconds old, subject to the original expiry and eviction. No
fifteen-minute wait is added. The longer period is a retention limit.
This recovered the missed opening in the original sample.

| Trial set at medium load | History | Resident confirmation | Visitor confirmation | Both above 99% |
|---|---|---:|---:|---:|
| Original 16 | 180 s | 99.64% | 9,202/9,216 (99.85%) | 15/16 |
| Original 16 | 180 s plus unresolved DMs | 99.64% | 9,208/9,216 (99.91%) | 16/16 |
| Fresh 16 | 180 s | 99.69% | 9,158/9,216 (99.37%) | 11/16 |
| Fresh 16 | 180 s plus unresolved DMs | 99.68% | 9,170/9,216 (99.50%) | 12/16 |

The fresh seeds are a check against choosing a policy on the same failures
used to develop it. Across both sets, compact-pending confirmed 18,378 of
18,432 visitor DMs (99.71%). The worst run was 97.57%. Conversations
starting in region 8 confirmed 99.60%, and those starting on the operator's
other networks confirmed 99.76%. Visitor delivery was 9.49% in ten seconds,
80.13% in a minute and 93.15% **confirmed** in three minutes. Group reach
was 99.88%, routine collection 98.46% and alarms 99.95%. The fresh sample
gained 12 visitor confirmations and lost 12 resident confirmations against
the shorter history. The benefit to visitors is modest.

With the longer eligibility rule, the original lighter case at 5,897 DMs/h
cleared the target in 16/16 for both groups. The heavy case at 8,732 DMs/h
did so in 13/16. Neither has its own fresh follow-up. Treat these as planning
points for the fixture. No per-household or per-route guarantee follows.

### What a move costs

For compact-pending the direct cost averaged 29.69 radio-seconds/h over
the two samples. In the original 16 trials, relative to compact-room-fixed
with the same outage, backhaul rose by 28.19 seconds/h (1.32%) and total
tower transmission by 41.60 seconds/h (0.53%). These totals overlap.
The corresponding 3,055 completed moves out of 3,072 attempts across
both sets took 80 seconds at the median and 180 seconds at p95. Of those
completed, 31 exceeded the assumed five minutes of overlap.

For a breakdown, the compact-room run uses a five-minute overlap assumption and a three-minute
home history. Each of the 24 visitors attempts one move per hour. Direct
incremental RF per hour across the entire network was 21.47 seconds of
binding records including hop retries, 2.23 seconds of replayed payloads,
3.37 seconds of tower control and 2.65 seconds of client control. That is
**29.71 radio-seconds/h**, about 1.24 seconds per scheduled move. Of the
23.70 seconds on inter-site links, 17.62 used backbone links. The rest
used feeders. The five control legs took about 339 record-hop attempts/h.
There was an additional opportunity cost. We reserved 89.23 seconds/h of
existing SR windows across the 12 receiving sites including unsuccessful
attempts. Do not add the whole reservation to actual transmitter time.

Against the same failure and the same 24 guests held stationary,
backhaul grew from 2,141.13 to 2,169.18 seconds/h, **+28.05 seconds
or 1.31%**. All tower TX, including that backhaul, rose from 7,889.23
to 7,930.17 seconds/h, **+40.94 seconds or 0.52%**. These paired totals
already include the radio effects of the control records. Resident
confirmation changed from 99.6412% to 99.6403%. Visitor one-minute
delivery moved from 81.85% to 80.15%. Group reach moved from 99.85% to
99.84%, routine collection from 98.57% to 98.45% and alarms from 99.97%
to 99.93%. The run preserves sensor opportunities. Receivers still lose
some readings.

Of 1,536 moves, 1,528 finished before the simulation ended. Eight were
still pending. No unfinished request was older than five minutes. Setup
took 80 seconds at the median, 180 at p95 and 290 at p99 among completed
moves. Twelve outlasted the overlap assumption. This is a measure of
coverage exposure. The client also misses ordinary service during each
contact beat. Continuous reception through a handoff remains unproven.

### Why keep recent messages at home

A separate control uses the older 416-resident layout with 48 per hub,
eight per quiet site, 24 per town, 8,443.5 resident DMs/h and 288 visitor
DMs/h. Resident dialogs stay within their own network in this control.
The same direct peering failure, applicants and conversation clocks apply.

| Attachment policy | Visitor confirmations | All six receipts | Direct extra RF seconds/h |
|---|---:|---:|---:|
| Lose old coverage immediately, no history | 93.70% | 87.76% | 29.78 |
| 120 s of overlap, no history | 97.30% | 94.14% | 29.61 |
| 120 s of overlap, 180 s of history | 99.79% | 99.35% | 31.59 |
| Same policy, a move every 15 minutes | 98.24% | 97.07% | 123.29 |

Keep the most recent eight inbound DMs and proofs per visitor at the
home anchor. Resend unexpired records in the history once after a new
binding commits. Use stable message IDs to suppress duplicate application
delivery. The repeat uses real capacity even when the old copy arrived.
The 120-second overlap comparison gained 230 confirmations per 9,216
planned messages. It spent 2.34 seconds/h directly on replay. Total
backhaul use grew by 7.23 seconds/h including status and changed traffic.

The 15-minute movement stress missed 57 scheduled moves because a previous
move was still pending. Of 6,087 starts, 6,040 completed and 1,541 of
those exceeded the assumed 120 seconds of overlap. Favor a usable existing
attachment. A stronger signal alone is a poor reason to switch repeatedly.

## Prefix pressure

Of the 512 network numbers in a region, one per household would consume
the entire space after 512 households even if every one had only a single
device. Extenders should usually take a cell ID from the parent. Independent
networks can still have a sponsor. Route a delegated range to the sponsor,
then check exact active assignments at its boundary. Local authorization,
the home directory and serving leases remain separate.

To isolate prefix cost, the following runs have identical traffic, 416
residents, no visitors, four devices on each of 16 extenders, 64 per hub
and 24 per town. The larger hubs carry a disproportionate load. About
2,809 of 8,418 ordinary DMs/h cross a backbone link. The four core
networks already exist. The extra prefixes share these physical sites.

| Policy | Extra prefixes across two regions | Direct update RF seconds/h | All backhaul seconds/h | DM confirmations |
|---|---:|---:|---:|---:|
| Parent cell | 0 | 0 | 2,120.15 | 99.33% |
| Static sponsor routes | 64 | 0 | 2,120.15 | 99.33% |
| Refresh each household every five minutes | 16 | 60.27 | 2,215.96 | 99.36% |
| Refresh each pair every five minutes | 32 | 120.82 | 2,304.29 | 99.34% |
| Refresh every individual prefix every five minutes | 64 | 234.35 | 2,449.27 | 99.33% |

The static case assumes prior assignment and stable forwarding handles.
It has no periodic per-prefix traffic by construction. Initial provisioning,
revocation and rekeying are outside that comparison. Repeating a 48-byte
record per prefix is a sensitivity test. A route bundle or a change-only
scheme would have a different cost. A small difference in measured delivery
under these traffic seeds is weak evidence for any improvement.

### Protect scarce numbers and airtime separately

* Make a prefix an explicit regional delegation. Require one accountable
  sponsor, reject overlap and record a lease generation. Private labels
  and additional local cells do not need a regional number. Never allocate
  a permanent number on receipt of a radio advertisement.
* Permit only the exact assigned prefixes on each authenticated feeder.
  Never take the sender's proposed transit permissions as authority.
  Ignore unchanged updates and bound the rate and queue depth for actual
  changes. Suspend fresh admissions when the home or return path is full.
  Keep existing DMs and receipts eligible.
* Announce stable aggregates on the backbone. Keep individual leases at
  the sponsor. Send changes on activation, withdrawal and failover. Expire
  abandoned delegations administratively and fence stale identity generations
  before reassignment. Reuse of an old subscriber address needs an explicit
  lifecycle beyond this simulation.

The abuse test offers one unassigned prefix claim per minute from every
already admitted extender, **960 claims/h**. Filtering at the sponsor
added 54.17 backhaul seconds/h above the static case. It used 44.93
seconds/h directly for claims on the feeder and zero on the backbone.
Forwarding the same claims across three tree edges added 410.55 seconds/h
in total, including 244.04 seconds/h directly on the backbone. Filtering
saved 356.37 seconds/h. Both runs confirmed about 99.34% of DMs. The
first-hop cost remains. The test measures traffic amplification, with no
invalid route installed. It does not simulate interference from unscheduled
transmitters.

At the [planning sizes](loracell-memory.md) of 16 bytes per route and
64 per policy, 64 extra individual entries cost 5,120 bytes at a gateway
that imports them all. A sponsor with 16 delegated prefixes needs 1,280
bytes of exact rows. Four aggregate rows cost another 320 bytes where
needed. These are incremental estimates. They exclude credential storage
and the existing neighbor queues. Reserving eight 80-byte cache slots per
visitor for 24 visitors adds 15,360 bytes at the home core. A target can
hold eight more per pending visitor. The existing duplicate table reached
4,096 entries and pruned expired entries without rejecting new work.
Provision for that peak.

## How the trials work

* The [dynamic workload](../tools/loracell_dynamic.py) concentrates traffic
  by site and time. Compare rows with the same resident and visitor trace
  hashes when isolating a policy. Changing population or offered rate
  changes conversations. Counts are per planned ordinary message, including
  replies that never start. The sender must receive an actual endpoint
  receipt before one hour from the dialogue opener. Short clocks run
  from message birth. A six-message conversation requires six confirmations.
* Runs last four hours with the middle two hours scored by opener. The
  other hours provide startup and follow-through traffic. Each resident
  offers 20 readings/h. The 192 alarms/h and 192 additional urgent DMs/h,
  weather, regional groups and event chat occupy real capacity. Ordinary
  DM rates exclude those traffic classes. Group reach scores resident
  regional subscribers. Visitors have DM and receipt permission only.
* The ring permits direct and preauthorized alternate paths. When the 5/34
  to 8/17 link fails, custody repair starts after 60 seconds. Use the
  alternate for two minutes after restoration. The historical cadence
  uses ten-second beats, a 30 ms guard, full schedules every 60 seconds,
  four custody report opportunities, 3% core erasure and the existing
  unequal feeder losses and outages. A roll of the control schedule does
  not confer admission.
* The guest already has an authenticated identity and a starting binding.
  At a scheduled move it requests a target, which contacts home for
  authorization. The target sends an offer, the client proves acceptance,
  the target commits at home and waits for activation permission. Home
  sends a release to the prior cell. The handset switches at a beat boundary.
  Late generations cannot reopen a binding. Old scheduling work is retired
  at cutover even if a release is delayed. Loss of release state and
  cleanup of stranded reservations are outside this model.
* The target consumes a whole existing SR access wave per contact attempt.
  The request uses a three- or four-byte address. A normal exchange uses
  SF8 and packets of 49 or 50, 64, 32 and 64 bytes. Backhaul setup records
  fit in 48 bytes by using space inside the record for the full name.
  Existing short handles carry subsequent traffic. Hop custody operates
  on the same 216-byte parcels as user traffic. The model assumes valid
  credentials, authorization outcomes and context availability. It does
  not benchmark cryptography or model handle exhaustion.
* Direct RF cost removes the tagged records from each transmitted parcel
  including retries. A mixed parcel retains its envelope. Totals also
  include standalone status packets, packing effects, changed user traffic
  and retries. Times sum across radios over the full four hours, divided
  by four. Parallel transmissions can overlap. Baseline timing carrier
  airtime is excluded.
* Visitors move within the same modeled coverage tier. Power and fading
  follow the client. The target uses the existing SR observation model
  with those link parameters. Motion clocks and overlap are assumptions,
  without a physical trajectory, building survey, discovery scan or extra
  link gain. The peer/internal split uses serving network at conversation
  opening. Transition conversations open from 360 seconds before through
  180 seconds after a completed switch. These cohorts can change with policy.
* The 64-resident hub sensitivity cases retain the older 48-position spare
  uplink rotation. Ordinary service still covers everyone. The boost tests
  extend this spare rotation to all 64, trade three SF8 contention positions
  for one SF10 every other MR beat, combine the offer and proof in one
  reserved window and use the existing sender retry. At the heavy mixed
  load this reduced setup p95 from 180 to 160 seconds but lowered visitor
  confirmation from 99.50% to 99.33%. The experiment changes multiple
  controls together. Favor the simpler schedule pending further tests.

## Reproduce

Case names ending in `-fixed` keep visitors stationary during the cut.
The earlier `fixed` control has a healthy ring. The `cut`, `no-copy`,
`cold` and `fast` variants isolate mobility on the legacy layout.
The `mix` family uses 64 hub residents and the `compact` family uses 48.
For `compact-one` there are three residents per extender and 12 visitors
in total. The `duo`, `home3` and `home4` cases are the standalone
two-, three- and four-person trials. Small households have a minimum
of one listener per modeled resident group.

The main sweep covers 46 cases with 16 seeds each. The independent
[follow-up trials](loracell-operator-holdout.csv) use 16 more seeds for
each of two replay policies. Use Python 3.11 from the repository root.
The worker count is adjustable. The seed range command uses Bash or Zsh.

```sh
python3.11 -B tools/loracell_operator.py --workers 12 > /tmp/roaming.csv
python3.11 -B tools/loracell_operator_report.py /tmp/roaming.csv > /tmp/roaming-summary.csv
python3.11 -B tools/loracell_operator.py --workers 12 --cases compact-pending compact-room --seeds {91301..91316} > /tmp/holdout.csv
python3.11 -B tools/loracell_operator_report.py --holdout /tmp/holdout.csv
python3.11 -B -m unittest discover -s tools -p 'test_loracell_operator.py'
shasum -a 256 -c docs/qk-cell-v1.sha256
```

Original software and documentation are MIT. Derived simulation CSVs
are CC BY 4.0, Jonathan Yantis. This offline work leaves frozen v1 and
the firmware targets unchanged. It establishes no hardware acceptance,
RF qualification or regulatory compliance.
