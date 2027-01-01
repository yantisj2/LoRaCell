# LoRaCell 2G (TDMA) · Delivery deadlines and selective upgrades

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

With one radio per site at 692 planned DMs/h, the original schedule reached
51.38% of regional listeners in a minute and 99.43% within an hour. The revised
local schedule reached 92.70% in a minute and 99.56% within an hour. Most of
the improvement is in waiting time. A separate measure matters for group chat.
Only 464 of 714 posts reached every listener on the revised schedule.

These are QK-TDMA simulation experiments. The frozen v1 design and firmware
are unchanged. See the [interactive comparison](../sites/loracell/public/compare.html#delivery),
[traffic assumptions](loracell-radio-comparison.md) and [mesh field audit](loracell-field-audit.md).

## What a success means

* Arrival means the intended recipient decoded a DM. Confirmation means the
  sender received the corresponding receipt. Both use all six planned messages
  per conversation, including replies that never became sendable. The short
  deadlines start when each message becomes ready. The entire dialogue closes
  one hour after the opener. A confirmed conversation requires all six receipts.
* Each regional group post has 103 intended listeners across 24 sites. Count
  each listener's first decode once, through one hour from posting. Group
  members send no individual delivery receipts. The simulation can observe
  a decode that a sender cannot verify. At least 95% means 98 or more people.
  At least 99% means 102 or more. The all-listener test requires all 103.
* Missed means missing at the deadline. Later human retries, app resubmissions,
  downloads from an archive and intermittent clients returning days later are
  outside this experiment. A 10-second success rate includes the entire
  denominator, including messages that never arrived.

## One radio per site

The light runs average 691.5 planned DMs/h and still offer 8,320 routine
readings, 192 alarms and 192 urgent messages each hour plus regional and
district groups and weather. Across the three graphs, each row scores 16,596
planned DMs and 73,542 listener deliveries. Replays reuse traffic across
networks and graphs. These counts are paired comparisons, not independent
field samples.

| 24 radios | DM ≤10 s | DM ≤60 s | DM by close | Receipt by close | All six confirmed | Group ≤60 s | Group ≤3 min | Group ≤1 h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Original | 49.14% | 77.04% | 99.95% | 99.89% | 99.53% | 51.38% | 95.82% | 99.43% |
| Local focus | 60.62% | 97.77% | 99.98% | 99.93% | 99.75% | 92.70% | 98.66% | 99.56% |
| Busy region | 57.90% | 97.35% | 99.98% | 99.95% | 99.75% | 91.21% | 98.73% | 99.56% |
| MeshCore US | 75.39% | 77.27% | 77.27% | 69.76% | 56.29% | 45.41% | 45.41% | 45.41% |
| Meshtastic MediumFast | 80.81% | 81.19% | 81.19% | 77.36% | 63.85% | 44.11% | 44.11% | 44.11% |
| Meshtastic LongFast | 58.48% | 64.05% | 64.12% | 61.77% | 59.62% | 16.91% | 16.91% | 16.91% |

The local schedule reached 73,219 listener deliveries by close. Every post
reached at least 98 people and 646 reached at least 102. Only 13.17% reached
everyone in a minute. The original schedule reached everyone within an hour
on 56.02% of posts. MeshCore US reached at least 98 people on 5.04% of posts.
The three mesh controls reached all 103 on zero posts. Source placement,
interference, direct reception and retry limits strongly influence this result.
Among submitted DMs only, confirmations were 99.95% for local focus, 84.53%
for MeshCore US and 90.10% for MediumFast. The planned denominator measures
how often a conversation can continue.

The local schedule delivered 86.13% of local DMs and 22.89% of intersite DMs
within ten seconds. It collected 98.62% of routine readings, up from 95.45%.
Aggregate infrastructure transmit time increased from 4,088 to 4,846 radio
seconds per hour. This sums simultaneous radios over the full four-hour run.
It is neither channel occupancy nor per-radio duty cycle.

## Selective upgrades under shifting demand

The first four seeds average 8,443.5 planned DMs/h, with 37.90% at one town.
Each row has 202,644 planned messages across twelve trials. Each trial scores
two hours. The three topology columns show confirmations pooled within that
layout. The pass count tests each trial separately against 99% before rounding.

| Radios and schedule | Star | Valley | Ring | Runs ≥99% | DM ≤60 s | Receipt ≤60 s | Group ≤60 s | Group ≤1 h | Readings |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 24 SF10 | 96.657% | 99.013% | 99.073% | 5/12 | 72.48% | 63.05% | 60.11% | 99.48% | 97.90% |
| 25 SF10 | 99.014% | 99.072% | 99.073% | 7/12 | 82.70% | 69.52% | 79.39% | 99.57% | 97.37% |
| 26 SF10 | 99.164% | 99.138% | 99.100% | 10/12 | 83.03% | 69.52% | 74.51% | 99.59% | 97.50% |
| 27 SF10 | 99.073% | 99.168% | 99.118% | 10/12 | 86.82% | 71.88% | 83.59% | 99.64% | 97.17% |
| 28 SF10 | 99.164% | 99.192% | 99.118% | 12/12 | 87.20% | 72.37% | 87.48% | 99.60% | 97.06% |
| 32 towns + hubs | 99.011% | 99.127% | 99.076% | 8/12 | 90.07% | 80.57% | 79.93% | 99.50% | 97.91% |
| 48 expanded | 99.082% | 99.095% | 99.005% | 9/12 | 90.89% | 85.26% | 83.70% | 99.49% | 98.29% |

At 28 radios, 201,231 messages arrived and 200,937 receipts came back. Of
1,707 planned messages without confirmation, 1,007 never reached submission,
406 were submitted but missed delivery and 294 arrived without a receipt.
Only 71.59% of local and 7.07% of intersite DMs arrived in ten seconds.
The 32-radio plan raised those to 80.99% and 20.77%. The 48-radio control
reached 80.96% and 47.42%. The main case for town radios is speed.

At 28 radios, regional groups reached 96.42% of listeners by three minutes,
98.76% by ten minutes and 99.60% by one hour. All 714 posts reached at least
98 people and 458 reached everyone. Routine readings fell 0.84 percentage
points relative to the revised 24-radio SF10 schedule. Critical sensor
delivery was 99.91%. The original 24-radio control confirmed 53.34% and
the local-focus schedule confirmed 88.28%. The busy schedule is important.

## Does 99% hold on new traffic?

No tested configuration sustained 99% of planned messages on fresh traffic.
The first check used eight new seeds without filtering and averaged 8,277 DMs/h.
The second used another eight at exactly the original average of 8,443.5 DMs/h.
For that second check, we counted planned six-message conversations before
simulating delivery for seeds 61301 through 61364. Among eight-seed subsets
matching the original mean, we chose the one with the least squared deviation
from that mean, breaking ties by seed number. The individual rates were 8,424,
8,418, 8,484, 8,430, 8,448, 8,457, 8,463 and 8,424 DMs/h.
No delivery outcome entered this choice. The same seeds replay across all
three graphs, so 24 runs represent eight traffic and RF populations.

| Plan | Confirmed at 8,277 | Confirmed at 8,444 | Runs ≥99% at 8,444 | DM ≤10 s | DM by close | Receipts / submitted | Group ≤60 s | Group ≤1 h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 24 SF10 | 97.79% | 97.84% | 6/24 | 43.78% | 98.46% | 98.80% | 61.51% | 99.80% |
| 25 SF10 | 98.90% | 98.75% | 12/24 | 44.77% | 98.96% | 99.49% | 78.94% | 99.90% |
| 26 SF10 | 98.91% | 98.78% | 11/24 | 45.85% | 99.00% | 99.49% | 76.39% | 99.91% |
| 27 SF10 | 98.94% | 98.80% | 12/24 | 46.04% | 99.02% | 99.49% | 86.16% | 99.90% |
| 28 SF10 | 98.92% | 98.77% | 11/24 | 46.07% | 98.98% | 99.49% | 86.77% | 99.90% |
| 32 towns + hubs | 98.90% | 98.25% | 7/24 | 57.13% | 98.56% | 99.28% | 82.50% | 99.82% |
| 48 expanded | 98.91% | 98.27% | 9/24 | 67.42% | 98.59% | 99.28% | 85.92% | 99.83% |
| MeshCore US | 60.60% | 60.50% | 0/24 | 64.12% | 65.14% | 84.16% | 32.15% | 32.15% |
| Meshtastic MediumFast | 62.21% | 61.68% | 0/24 | 58.32% | 64.28% | 86.81% | 20.35% | 20.35% |
| Meshtastic LongFast | 37.29% | 36.97% | 0/24 | 22.98% | 39.73% | 72.32% | 5.01% | 5.30% |

All columns after the first check use the matched set. At 28 radios, 400,290
of 405,288 planned DMs returned a receipt and 65,747 of 67,548 conversations
returned all six. Of the 4,998 missing confirmations, 2,954 messages never
became submissions before close, 1,161 failed after submission and 883 arrived
without a receipt. A lost early message can block multiple later replies.
An intervention that recovers only those 883 receipts cannot by itself
reach 99% with a fixed number of submissions. The priority for the next test
is earlier recovery of stalled conversations, while keeping group copies
and routine sensor service within their existing budgets.

At 28 radios in the matched run, 1,336 of 1,479 posts reached all listeners
and 152,183 of 152,337 listener deliveries succeeded. The same layout reached
everyone on only 458 of 714 original posts. Persistent weak links matter.
Do not extrapolate complete group delivery from a mean listener probability.
The small differences between 25 through 28 radios are within the variation
across runs. The first extra hub radio is most useful on the star. At the
matched rate, star confirmation rose from 96.235% to 98.749%. The valley
rose from 98.565% to 98.795% and the ring stayed at 98.715%.

## What changed on air

* The [shared calendar](../tools/loracell_shared.py) gives each of the four
  busy towns six assigned access groups, two uplink opportunities per client.
  Receipts use real uplinks. Within one ten-second beat, an SF7 feeder can
  deliver into an SF9 backbone round before the outbound feeder. Client
  access fills space around the link block. Quiet sites rotate feeder turns.
  Normal sensor and alarm appointments remain. This takes space from
  optional access, including some opportunistic MR neighbor listening.
* The local plan (`rangefast`) uses three paired backbone exchanges and four
  quiet feeder turns per direction. The busy plan (`settle`) uses four and
  three respectively. Both reserve three town feeder turns per direction and
  use available room for up to six more town downlinks. The `range` variants
  lengthen two MR downlinks from SF9 to SF10. The extra time is charged.
* One extra board goes to the summit on a star or the middle hub 1 on a
  valley. It can talk to an idle neighbor. A full ring already uses both
  ends of every scheduled pair, so the single extra board there is idle.
  With two, three or four additional boards, hubs 0 through 1, 2 or 3 can
  exchange on the additional channel outside normal backbone turns. These
  plans use the three-round main schedule. Traffic and radio count change
  separately from the number of parallel opportunities.
* The [town alternatives](../tools/loracell_targeted.py) first add a board
  at each hub, then equip the busiest towns in rank order. At 32 radios
  the dedicated-link plan alone confirmed 89.47%. Letting the busiest town
  reuse its second radio in six disjoint private downlink windows raised this
  to 99.07%. The 30- and 31-radio versions passed 6/12 runs each. The 31-radio
  version was the first of this family to clear all three pooled layouts.
* A pending backhaul transfer containing group data may retry after a beat.
  The revised regional broadcast sends three early copies and schedules
  a fourth nine beats after the third. Clients can request repairs for gaps.
  Normal private gap recovery allows up to six copies. The `retry2` test
  instead inserted another blind copy after twelve beats for estimated
  margins below 6 dB, delaying feedback. This reduced 26-radio confirmation
  from 99.13% to 98.00% on the original seeds.

All tower paths retain PPS, 30 ms guards, four feedback opportunities and
60-second full schedules. A site uses local Wi-Fi between boards. Every
intersite link uses LoRa. The calendar checks radio overlaps and the
simulator charges transmissions. Simultaneous links assume adequate channel
and antenna isolation. The model does not qualify real receiver blocking,
adjacent-channel performance, synchronization, regulatory limits or client
battery life. The layouts are fixed trials with stationary users. There is
no online selection based on future demand.

## Reproduction and data

See the [offline commands](../sites/loracell/PUBLISH.md#reproduce-the-delivery-deadlines).
The [deadline scorer](../tools/loracell_delivery.py) records first arrivals
at 10, 60, 180, 600 and 3,600 seconds. Use the `listeners3600` column for
the one-hour deadline. The older `regional_heard` counter can include a
transmission that started before expiry and ended after it.

* [Original deadlines](loracell-delivery.csv) and [individual trials](loracell-delivery-seeds.csv)
* [Traffic-matched check](loracell-delivery-matched.csv) and [individual trials](loracell-delivery-matched-seeds.csv)
* [Unselected check](loracell-delivery-check.csv) and [individual trials](loracell-delivery-check-seeds.csv)
* [Selective placement](loracell-targeted.csv) and [individual trials](loracell-targeted-seeds.csv)

Source and documentation are MIT. Original datasets are CC BY 4.0, Jonathan Yantis.
