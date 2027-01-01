# LoRaCell 2G (TDMA) operator datasheet

**QK-TDMA · Five-second service · Simulation preview**

The service targets are **99.9% sender confirmation** for reliable
direct messages and **99% delivery per intended group listener**.
The simulator measures first delivery and receipt time separately.
Each rate below comes from a separate test. Five-second regional service
uses two sets of radio slots per 10 s authorization. A 10 s delivery
deadline is a separate measurement. Field performance is unverified.

[Ad hoc networks and mesh gateways](ADHOCNET.md) · [Engineering data](docs/capacity/engineering.csv) · [Verify the figures](docs/capacity/method.md#check-the-datasheet) · [Controller replay](docs/capacity/firmware-replay.md)

[Municipal](#municipal-service-tiers) · [Messaging](#messaging) · [Access](#client-access-under-pressure) · [Radio sizing](#radio-sizing) · [Backhaul](#backhaul) · [Sensors](#sensors) · [ATAK](#atak) · [Mobile](#mobile-service) · [Operations](#operations) · [Test data](docs/capacity/method.md)

## Municipal service tiers

**18,430 of 18,432 authorized alert copies confirmed in 180 seconds
(99.989%).** A 24-site network sent each of 9,216 alarms to two
dispatch desks, one direct and one through another region. The receiving
application returned a receipt to the source region. **23 of 24** runs
met 99.9%. One missed sensor uplink cost both destinations.

With a [shared SF10 fallback at a neighbor](docs/capacity/municipal-rescue.md),
all 18,432 copies returned receipts in the matched replay. All 24 runs
passed. This optional rescue uses a prearranged receive window. The
table below retains the baseline so the missed uplink stays visible.

**Municipal backup is opt-in.** Enabling it protects alerts, urgent
messages and their receipts on authorized alternate paths. Sharing
spare turns with routine work requires a second option. The table
uses priority traffic alone on the backup.

| Tier · outcome within 180 s | Balanced | Sensor-heavy | Chat-heavy |
|---|---:|---:|---:|
| 1 · Alert receipts | 100% | 99.967% | 100% |
| 2 · Urgent dispatch receipts | 99.74% | 99.19% | 98.83% |
| 3 · Community DM receipts | 88.74% | 74.22% | 39.10% |
| 3 · Bulletins received | 90.94% | 75.35% | 40.76% |
| 3 · Samples received | 71.61% | 52.61% | 19.79% |

**Provision the queue and the route together.** With the same input and
15-minute cuts, a first-in, first-out queue with backup returned **48.97%**
of alert receipts. Priority alone returned **87.81%**. With both, all
**2,304** copies created during the cuts reached dispatch.

Backup raised total peer TX by **39.3 seconds per hour** across
all border radios under these outages. The alternate carried 30.3
seconds/h, rising to 104.2 seconds/h with routine sharing.
[Backup and queue tests](docs/capacity/engineering/backup.csv)

The border radio keeps 32 of 192 queue entries for alerts and a further
24 for urgent dispatch. Critical receipts inherit priority. Community
receipts go ahead of new routine work. The percentages above include
all offered traffic at the border, including samples that never made
it there. Reserve each destination and its return path by agreement.

[Peer design and loads](docs/capacity/qos-peering.md) · [Matched trials](docs/capacity/engineering/controls.csv) · [Cell priority](docs/capacity/qos.md)

## Messaging

A local conversation uses one cell. Traffic between cells on a tower
uses local IP. Traffic between towers also needs LoRa backhaul, including
room for the return receipt.

**Dedicated DM tests.** The first four rows show the highest tested
load that cleared 99.9% in all eight runs. The last row covers 24
regional trials. Rates are rounded offered DMs per hour, per site for
the first four rows and network-wide for the last. Final rates pool
the counts. Passes use each run's unrounded fraction.

| Scope | DMs/h | ≤10 s | Final | Passes |
|---|---:|---:|---:|---:|
| One cell | 891 | 74.81% | 99.993% | 8/8 |
| On site | 3,633 | 70.82% | 99.993% | 8/8 |
| Peer 4+2 | 3,627 | 54.45% | 99.986% | 8/8 |
| Peer 4+4 | 3,627 | 56.36% | 99.996% | 8/8 |
| Region | 2,771 | 60.86% | 99.977% | 23/24 |

The next loads missed at 1,047, 4,253, 4,250 and 4,250 DMs/h
respectively. Two extra backhaul radios improved latency and the
worst run at the same offered rate. [Site trials](docs/capacity/engineering/sites.csv)

One short-range cell serves 24 clients in the first test. The next three use four
short-range cells and 96 clients per site. **4+2** means four access
radios plus two dedicated backhaul radios at each end. Peer links use
six exchange pairs per 10 s frame. The regional layout has 416 clients,
24 sites and 28 radios. The layouts use different demand and schedules.

**How to read the clock.** The 10 s column counts first delivery to
the recipient. The 60 s measure counts receipts back at the sender.
Both start when each message is ready. Final confirmation requires a
receipt before the conversation turns one hour old. All six planned
turns count, including replies blocked by a lost opener. Group posts
expire one hour after publication. Each listener counts once per post.

### Regional reliability

At about 2,771 DMs/h, the standard policy returned **132,954 of 132,984**
receipts. One star run returned 5,570 of 5,580, or 99.821%. Reducing the
load to 2,075 DMs/h still left two runs below target. The simulation has
yet to establish a regional rate that guarantees three nines.

| Retry | ≤60 s | Final | Pass |
|---|---:|---:|---:|
| Standard | 93.80% | 99.977% | 23/24 |
| Earlier | 93.62% | 99.978% | 22/24 |
| Longer | 93.81% | 99.983% | 23/24 |

Extending recovery returned seven more receipts with 60.92% delivered
within 10 s. The worst run reached 99.892%. Keep the standard policy as
the bench baseline. Both alternatives also allow a missing original
message to travel with the receipt inquiry.

**Time to confirmation.** At 2,771 DMs/h the median
message arrived in **7.7 s**. The standard policy took over 13 minutes
to return 99.9% of receipts across all 24 runs combined.

| Outcome | Median | 95% | 99.9% |
|---|---:|---:|---:|
| Delivered | 7.7 s | 39.4 s | 546.7 s |
| Confirmed | 19.6 s | 67.5 s | 790.5 s |

**Group only.** At a nominal 480 posts/h to 103 other members,
94.80% of deliveries arrived within 60 s and 99.88% by expiry
(2,389,045 of 2,391,969). All 24 runs cleared 99%. At 600 posts/h
19 passed. At 960 posts/h none passed. Counts are per listener.
[Regional tests](docs/capacity/engineering/regional.csv)

**Overload.** The largest regional test confirmed **16,644 DMs/h** at
22,329 offered/h. Only 74.54% were confirmed. Throughput was still rising
at the last test, so the absolute maximum remains open.

[Service targets](docs/capacity/targets.csv) · [Deadlines](docs/capacity/times.csv) · [Site runs](docs/capacity/sites.csv) · [Regional overload](docs/capacity/dm.csv)

## Client access under pressure

**Limit new conversations first.** A busy cell can pause new DM starts
using a permission bit in its existing grant. A client keeps one request
locally for up to 30 s, then reports busy. Its registration stays valid.
Ongoing exchanges, receipts, priority messages, multicast and sensors
continue. This trial allows six starts in reserve and replenishes one
every 20 s. Multiple clients may use the same grant.

**One short-range cell, 24 clients.** Rates are per hour. The 10 s
column counts messages delivered on time, including any wait before
access. Final is the receipt share of admitted turns. Each row pools
eight trials. The first row keeps access open for comparison.

| Demand | Allowed | ≤10 s | Final |
|---|---:|---:|---:|
| 2,418 | 2,418 | 108 | 52.114% |
| 2,418 | 1,081 | 703 | 99.983% |
| 3,635 | 1,079 | 686 | 99.954% |
| 4,840 | 1,077 | 673 | 99.919% |

At 2,418 DMs/h the gate increased timely deliveries **6.5×**. All
requesting clients got access at least once. Delayed starts waited
14.6 s on average. The tradeoff was 1,081 confirmed DMs/h versus
1,260 with open access. Only **44.68% of original demand** was confirmed.
All eight gated runs cleared 99.9% of admitted turns at that load,
compared with six at 3,635 and seven at 4,840. Even at 1,047 DMs/h the
gate returned busy for 4.9% of starts, so leave quiet cells open.

**Two sites.** At 7,245 DMs/h per site with four access and two backhaul
radios each, the same gate raised timely deliveries from 692 to 1,941/h.
It confirmed 99.997% of admitted DMs across four passing trials and
59.55% of original demand.

**Regional limits.** At 6,972 DMs/h with mixed traffic, applying the gate
everywhere raised confirmation from 99.620% to 99.876% of admitted DMs.
Only six of 12 trials passed. Timely deliveries fell from 3,593 to
2,663/h. Gating just the two busiest towns yielded 2,676/h and 99.772%.
All alarms arrived within three minutes in each case and group reach
exceeded 99% overall. Use the gate on saturated access cells. A source
limit alone cannot reserve capacity along the entire route.

[Overload tests](docs/capacity/qos.md) · [Access results](docs/capacity/gates.csv) · [Admission model](docs/capacity/method.md#client-access-under-pressure)

## Radio sizing

One access radio serves one logical cell in these tests. Backhaul radios
add inter-site capacity. A four-cell SR site has **512 scheduled client
positions**, including on an eight-radio site with four backhaul radios.

| Cell | Positions | Uplink | PHY kb/s |
|---|---:|---:|---:|
| Short (SR) | 128 | SF5 | 52.1 |
| Medium (MR) | 64 | SF7 | 18.2 |
| Long (LR) | 32 | SF9 | 5.86 |

[Profile rates](tools/qk_profiles.py) use 500 kHz and coding rate 4/6.
Headers, guards, control and retries consume airtime. LR is a reference
profile. The regional test uses four MR hubs with two radios each,
four SR towns and 16 outer SR sites. That gives **2,816 positions**
across 24 cells. The normal roster fills 48 per hub, 24 per town and
eight per outer site.

### Where another radio helps

Both sites originate **4,851 DMs/h each** to the other site. Each has
96 clients. Pairs are two-way exchanges per backhaul radio per 10 s
frame. The last column counts runs at or above 99.9% before rounding.

| Split | Pairs | Final | Passes |
|---|---:|---:|---:|
| 4 + 1 | 6 | 77.759% | 0/4 |
| 4 + 2 | 4 | 99.880% | 2/4 |
| 4 + 2 | 6 | 99.903% | 3/4 |
| 4 + 3 | 6 | 99.897% | 2/4 |
| 4 + 4 | 2 | 99.857% | 2/4 |
| 4 + 4 | 4 | 99.869% | 2/4 |
| 3 + 5 | 2 | 97.670% | 0/4 |
| 2 + 6 | 2 | 58.580% | 0/4 |

The six-radio layout also passed four runs at 4,551 DMs/h, but missed
one at 4,251 DMs/h. The first table uses the lower planning point.
The samples do not establish a continuous range of passing loads.

**Try more exchanges before adding radios.** With four access and two
backhaul radios, increasing from four to six pairs raised 10 s delivery
from 17.20% to 43.16%. One run still missed the final target. For faster
delivery, the six-radio layout at 3,621 DMs/h returned 91.27% of receipts
within 60 s and cleared three nines in all four runs.

The [two-site model](tools/loracell_site_capacity.py) schedules one local
Wi-Fi bus per tower, 3 ms per transaction, 0.1% loss and two retries.
It recorded four missed transactions across 25.03 million attempts in
488 site runs. Both sites need matching backhaul hardware. Co-located
radio isolation and Wi-Fi performance still need bench verification.

## Backhaul

An outer site gets one uplink and one downlink every **5 s** under a
10 s authorization frame. The regional calendar reserves the following
lossless capacity in each direction, using four 48-byte records per packet.

| Regional link | Records/h | bit/s |
|---|---:|---:|
| Outer feeder | 2,880 | 307 |
| Town feeder | 4,320 | 461 |
| Star spoke | 4,320 | 461 |
| Ring link | 5,760–7,200 | 614–768 |
| Line center | 4,320 | 461 |
| Line end | 8,640 | 922 |

**Dedicated SF9 backhaul.** These separate saturation runs keep both
directions busy with 9% packet loss, selective retries and local staging.
Rates average the two directions. Records count once at the receiving router.

| Links × pairs | Ceiling/h | Received/h |
|---|---:|---:|
| 1 × 2 | 2,880 | 2,623 |
| 1 × 6 | 8,640 | 7,488 |
| 2 × 6 | 17,280 | 14,973 |
| 4 × 2 | 11,520 | 10,491 |
| 4 × 4 | 23,040 | 20,384 |
| 4 × 6 | 34,560 | 30,008 |

At the fastest setting, **3.20 kb/s** of 48-byte records cross in each
direction. A DM and its receipt each use a record. For 600 outbound and
300 inbound DMs/h, budget at least 900 records/h **each way** on every
traversed link. [Backhaul runs](docs/capacity/engineering/links.csv)

## Sensors

One report carries a 16-byte reading. Clients can batch up to four readings
at their three-minute appointment. Counts below are unique readings per
hour. Timely means less than 180 s from sampling, including time in the batch.

| Scope | Offers | Arrivals | Timely |
|---|---:|---:|---:|
| 1 SR | 2,560 | 2,550 | 2,127 |
| 4 SR | 10,240 | 10,208 | 8,537 |
| 4 SR | 40,960 | 34,147 | 33,711 |
| Region | 56,320 | 53,592 | 41,759 |
| Region | 225,280 | 94,814 | 40,380 |
| Packed | 225,280 | 109,429 | 55,908 |
| Local | 225,280 | 167,077 | 166,321 |

The first three rows collect on site. The last four use all 2,816 regional
positions. The packed test filled the eighth 24-byte record in a
216-byte backhaul packet, raising collection **15.4%** at peak load.
Even then, only 48.57% reached their configured collectors. Local
collection at the serving towers raised this to 74.16% and leaves
onward delivery to the operator.

[Sensor runs](docs/capacity/engineering/sensors.csv) · [Collector options](docs/capacity/engineering/collectors.csv) · [Sensor caching](docs/capacity/sensor-cache.md)

## ATAK

The [native Cursor on Target companion](tools/lc_tak) models positions,
addressed messages, check-ins, HELP, CANCEL and team map points. The
dedicated test uses 48 mobile clients, three two-radio mobile towers,
two fixed gateway radios and direct dispatch. No municipal traffic shares
these links. A run must clear 95% confirmation within 60 s and 99.9%
by the 180 s deadline, meet track and team point targets and stay within
the airtime budget.

| Addressed/h | Confirmed ≤180 s | All checks |
|---|---:|---:|
| 408 | 13,055/13,056 | 15/16 |
| 768 | 24,576/24,576 | 16/16 |
| **1,128** | **36,095/36,096** | **16/16** |
| 1,488 | 47,616/47,616 | 15/16 |
| 1,848 | 59,135/59,136 | 15/16 |
| 2,208 | 70,656/70,656 | 15/16 |
| 2,568 | 82,175/82,176 | 14/16 |

At **1,128/h** the sender got 35,999 receipts in a minute. Team points
reached 4,602 of 4,608 listeners in 60 s. Every higher load missed
the team point target in at least one run. At 408/h a single lost
receipt out of 816 put one run below 99.9%.

[Eight seeds and two mobile routes](docs/capacity/engineering/atak.csv) · [Extended stress failures](docs/capacity/atak.csv) · [Mobile layout](docs/five-second/mobile.md)

## Mobile service

**At 120 km/h, 4,579 of 4,608 messages were confirmed.** Seven of
eight simulated runs cleared 99%. Five of eight convoy runs cleared that
target. No speed is qualified for field use.

Three LR cells cover a 36 km loop on the 24-site ring. Each keeps
four resident positions in use and admits up to 16 visitors. Moving
clients prefer LR. After a minute stopped they prefer a nearby SR cell.

| Trip | ≤3 min | Final | Moves | ≥99% |
|---|---:|---:|---:|---:|
| Mixed | 82.49% | 99.52% | 95.94% | 7/8 |
| 120 km/h | 79.77% | 99.37% | 99.35% | 7/8 |
| Convoy | 69.64% | 99.13% | 94.69% | 5/8 |

Each row covers 24 visitors and 4,608 planned DMs. The first two
percentages count returned receipts. The Moves column shows completed handoffs
among attempts. The last column counts runs reaching 99% final
confirmation. The worst dispersed highway run confirmed 562/576 (97.57%).

**Tower selection.** A two-bit load hint fits the 18-byte ID.
Advertising every 10 s costs 10 s/h of RF per LR site. With the hint
and a hold on rapid returns, mixed trips made 207 quick returns to
the previous cell versus 304 with signal alone. Five fewer DMs
confirmed. The same policy recovered 23 convoy receipts.

With mixed visitors, resident confirmation went from 99.61% to
99.54% and one-minute group reach from 87.50% to 85.95%.
All 3,072 alarms arrived within three minutes in both cases.

[Route tests and airtime](docs/capacity/highway.md) · [Per-run results](docs/capacity/capacity-ads.csv)

## Operations

**Idle clients and admission.** A network has [32,767 home IDs](docs/loracell-interregion.md).
Above 1,024 registrations, [both directory holders need SD storage](docs/loracell-core/configuration.md#directory-and-sd).
Idle registrations consume directory space. Scheduled positions, admission
rate and live traffic each have separate limits.

| Single scheduler | Completed/s | Per hour |
|---|---:|---:|
| Open join | 0.0115 | 42 |
| Credentialed join | 0.0275 | 99 |
| Booked join | 0.0908 | 327 |
| Renewal burst | 0.0265 | 95 |

These are first-hour averages with 500 waiting, 5% message loss, one
admission window per 10 s and no application traffic. Count the client's
decoded final grant. Staggering renewal across three days cleared
16,384/16,384 attempts over four 4,096-client trials per site type.
[Join, renewal and restart tests](docs/capacity/admission.md)

**Target wake time.** Eligible clients check the schedule every 30 s
in standby and every 10 s during activity. The active hold is 90 s,
extended to 180 s for two-way exchanges. The table shows scheduled
receive time per eligible client per hour on the 416-client mixed network.

| Regional DMs/h | Checks/h | RX s/h | Saved |
|---|---:|---:|---:|
| 656 | 159 | 80 | 86% |
| 5,630 | 215 | 235 | 58% |

At 5,630/h, continuous monitoring budgeted 559 s/h for the same clients.
Standby reduced 10 s DM delivery from 54.94% to 53.93%. Both modes confirmed
99.81% by close. Continuous group and priority listeners are excluded
from these savings. [Wake-time accounting](docs/capacity/wake.csv)

## Mixed operation

On the same 24 sites with sensors, groups and priority traffic, first
delivery within 10 s held near **60%** at 2,771 ordinary DMs/h. The
standard policy returned 132,924 of 132,984 receipts. Extending recovery
returned nine more, with almost no change in first delivery time.

| Retry | ≤10 s | Final | Pass |
|---|---:|---:|---:|
| Standard | 60.09% | 99.955% | 18/24 |
| Earlier | 60.01% | 99.964% | 19/24 |
| Longer | 60.04% | 99.962% | 22/24 |

With longer recovery, all **9,216 alarms** arrived within 180 s and all
24 runs cleared the group target. Two priority messages lacked receipts,
up from one. Collectors received 394,092 of 399,360 routine readings,
51 fewer than standard. The longer window merits a bench comparison.

**Busy municipal replay.** At 8,424 ordinary DMs/h on a ring with
416 clients and 832 additional sensors, the compiled HTV4 queue and
local IP code matched Python. Recipients got 16,704 of 16,848 DMs.
Senders received **16,633 receipts (98.72%)** by close and 13,260
within one minute. All 384 alarms arrived within 180 s. Enabling shared
ATAK returned 264/264 ATAK receipts in a separate simulation. Ordinary
receipts stayed below 99%, so the combined test failed.

The [host replay](docs/capacity/firmware-replay.md) uses seed 61305.
Python schedules the radio turns and simulates RF. The result covers
selected controller functions. Device timing and on-air performance
remain open bench tests.

[Mixed runs](docs/capacity/service.csv) · [Cell counts](docs/capacity/cells.csv) · [Reproduce the tests](docs/capacity/method.md) · [Bench checks](docs/five-second/bench.md)

These are planning estimates from simulation. The [model limits](docs/loracell-simulator-verification.md)
apply. Field capacity, Android interoperability and battery life remain
unverified.

[Back to LoRaCell](README.md) · © 2026 Jonathan Yantis · [MIT](LICENSE) · [Data CC BY 4.0](PROVENANCE.md)
