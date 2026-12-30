# How reliably can QK Cell v1 carry a conversation?

Independent design review · 29 December 2026 · Jonathan Yantis · MIT · Generated data CC BY 4.0

**Keep managed access for predictable traffic and repeat speakers. The first
limit visible at the resident load is timely conversation, especially between
sites.** In a fresh run of the [frozen v1 model](qk-cell-v1.md), 97.73% of
intersite exchanges delivered all six posts before their individual one-hour
expiries. Only **59.65%** delivered every post within a minute of submission.

These are offline results for admitted, stationary users with working towers.
There is no matched over-the-air comparison with MeshCore. The evidence supports
testing the managed design under load. It cannot establish a capacity advantage
over a lightly loaded, already connected pair of radios.

## What a recipient experiences

I replayed the [packed candidate](qk-simplify.md) with the eight resident seeds,
six consecutive forced grant misses per half-hour for weak clients and the
[existing mixed workload](qk-cell-load.md#method-and-reproduction). The region
has 1,296 clients and 24 towers. SR, MR and LR denote short, medium and long
range. An exchange is six alternating private posts between two endpoints.
Each post has its own deadline. Success means first destination decode.

| Endpoints | Exchanges | Individual posts within 60 s | All six within 60 s | All six before expiry |
|---|---:|---:|---:|---:|
| Same SR tower | 16,203 | 94.77% | 12,861 (79.37%) | 16,069 (99.17%) |
| Same MR tower | 1,473 | 80.50% | 672 (45.62%) | 1,445 (98.10%) |
| Same LR tower | 41 | 70.33% | 11 (26.83%) | 40 (97.56%) |
| Different towers, all roles | 3,831 | 87.23% | 2,285 (59.65%) | 3,744 (97.73%) |
| All | 21,548 | 119,470 / 129,288 (92.41%) | 15,829 (73.46%) | 21,298 (98.84%) |

Across the eight seeds, the fraction meeting all six one-minute deadlines
ranged from 70.58% to 77.00%. The same-tower LR sample is small. Most LR
traffic leaves the site by design.
Even two different SR towers met the six deadlines in only 578 of 835 exchanges
(69.22%). Locality, queue load, link margin and the mix of listening states vary
together here. Isolating the cost of a relay needs paired endpoints and paths.

**Most scripted exchanges could not have been replies at the offered times.**
In 5,560 of 21,548 exchanges, each of the first five posts had arrived by the
time the next was submitted. Across sites that fell to 320 of 3,831 (8.35%).
The workload deliberately sends replies after late or missing messages. This
check assumes zero human response time and ignores the sixth delivery. It
diagnoses a mismatch between offered pace and service. A causal chat workload
would generate different traffic and latency.

**Some recipients missed every post.** Counting all private offers in the middle
two hours recovers 131,868 successful decodes from 132,269 offers. Grouped by
*receiving* role, 8 of 732 LR recipients with traffic got nothing by expiry,
as did 6 of 3,393 MR and 0 of 4,608 SR. Within 60 seconds those counts were
26, 77 and 0. A recipient counts once per seed, with at least one offer.
Different offer counts limit comparisons. These observations do not establish
persistent dead zones.

Run `python3 -B tools/qk_review.py` from the repository root.
The [observer](../tools/qk_review.py) records construction order before the
generator renumbers posts by time. It checks every seed against the original
offer, 60-second and delivery totals. It scores an exchange only if all six
posts were offered in the middle two hours of the four-hour run. This excludes
2,981 boundary posts and slightly favors shorter exchanges. Every missing
decode counts as a failure. Posts share sites, traffic patterns and outages
within each population. Treat the pooled fractions as descriptive.

## What management buys, and when it loses

QK combines reserved sensor access, leased uploads, shared contention, paging,
scheduled downlinks and repair. Removing leases still leaves a clocked,
grant-controlled network. In the [four-speaker screen](qk-simplify.md#features-worth-retaining),
removing leases took 10-second delivery from 81.13% to 35.06%. Removing private
gap requests in a different, resident SR screen took delivery by expiry from
99.77% to 90.61%. These component tests against the reference isolate the
value of leases for repeat talkers and of feedback for eventual delivery.
That advantage need not transfer to a crowd. The [SR scheduler](../tools/qk_conversations.py)
opens all express positions to contention after more than six distinct senders
upload posts successfully in four beats. The [focused plan](../tools/qk_slots.py)
also clears assignments above nine in twelve beats.

A simple comparison separates access from forwarding. With independent Poisson
attempts of equal duration on one channel, every overlap fatal and no sensing
or capture, let `G` be attempts per packet time including retries. The chance
of an isolated attempt is `exp(-2G)` for pure ALOHA and `exp(-G)` for
perfectly slotted ALOHA with zero guard. A competing start can occur in two
packet times or one slot, respectively. See the [single-channel analysis](https://www.mdpi.com/1424-8220/19/4/838).

| Attempt load | Pure ALOHA | Slotted ALOHA |
|---|---:|---:|
| 0.03 | 94.18% | 97.04% |
| 0.30 | 54.88% | 74.08% |

For one reserved opportunity, suppose timing, permission and a usable slot
coincide before the deadline 95% of the time. With identical data-link losses
and no competing transmitters in that slot, 95% beats both busy cases and
loses to the lightly loaded slotted case. The 95% is illustrative. A fair
service comparison must count how many chances fit before expiry, including
waits, guards, control, sleep and reverse traffic. The v1 downlink occupancy
percentage is a fraction of scheduled positions and cannot be used as `G`.

## What other networks show

- **MeshCore.** Its [reference chat code](https://github.com/meshcore-dev/MeshCore/blob/main/src/helpers/BaseChatMesh.cpp)
  can flood a message to an unknown path, return a path with an acknowledgment
  and reuse a learned direct route. [Repeater settings](https://github.com/meshcore-dev/MeshCore/blob/main/docs/cli_commands.md)
  include flood limits, separate randomized delays for flood and direct traffic,
  and optional channel activity detection. Compare a warm path separately from
  discovery and a stale path after movement. A warm pair can avoid QK's grant
  wait. Discovery can reach around a missing relay at the price of additional
  competing transmissions. The [RIPE 93 observer in Sofia](https://labs.ripe.net/author/fernandodpr/a-meshtasticmeshcore-bridge-at-ripe-93-what-i-built-what-it-measured-and-what-it-didnt/)
  heard about 16,350 flood and 1,150 direct packets in nearly five days.
  One receiver samples only decoded traffic. It lacks the submitted messages
  and intended receivers needed to estimate delivery or retransmissions per post.
- **Meshtastic.** Its [mesh algorithm](https://meshtastic.org/docs/overview/mesh-algo/)
  uses channel sensing, randomized waits, managed flooding and learned next
  hops for directed traffic. Hearing a broadcast repeated can produce an
  implicit acknowledgment. Measure reception separately at every subscriber.
  Both mesh implementations combine routing choices with access controls.
- **Slotted LoRaWAN and carrier sensing.** A [24-node single-channel experiment](https://www.mdpi.com/1424-8220/19/4/838)
  measured 15% versus 2.6% payload throughput under heavy confirmed traffic
  with slotted and standard operation. Backoff changed the realized loads.
  The [LMAC indoor test with 50 colocated nodes](https://chaojiegu.github.io/assets/pdf/LMAC-TOSN.pdf#page=14)
  reported 1.52–2.21 times ALOHA goodput across three sensing and channel
  selection schemes. Neither result measures end-to-end chat. A comparison
  limited to pure ALOHA would miss less centralized ways to reduce collisions.
- **Scheduled LoRa.** [LoRaHART's 40-node testbed](https://drops.dagstuhl.de/storage/00lipics/lipics-vol335-ecrts2025/html/LIPIcs.ECRTS.2025.10/LIPIcs.ECRTS.2025.10.html)
  achieved mean on-time gateway reception of 97% under moderate and high
  indoor demand. It used an eight-demodulator gateway, periodic uplinks,
  multicast feedback and retry time. Count actual simultaneous receive paths
  and reserve return capacity before transferring that result to any design.

## Where to challenge v1 next

These are experiments for comparison. The frozen profile stays unchanged.

1. **Isolate access.** Replay identical offers on identical paths with pure
   ALOHA, slotted contention, carrier sensing and v1. Match payload, spectrum,
   physical rates, radio count, retry budget and listening time. Include a
   sparse case, simultaneous alarms, four SR speakers and three LR speakers.
   The [earlier load sweep](qk-cell-load.md#concentrated-senders) found 31
   LR overflows in 3,401 offers despite only 51.5% downlink use. Track oldest
   unsent post and time to first successful upload alongside occupied slots.
2. **Break feedback.** Lose the first grant after a successful upload, then
   consecutive maps long enough to exhaust selector history. The [pipeline](../tools/qk_conversations.py)
   reconciles batches using simulated reception state before the next grant.
   [Shared collisions](../tools/qk_beats.py) erase all contenders. Real
   [LoRa overlaps can leave one frame decodable](https://pure.tudelft.nl/ws/files/55547256/WiNTECH2018.pdf#page=9).
   Measure unconfirmed backlog, repeated airtime, mistaken releases and weak
   sender starvation under unequal powers. Run correlated outages of timing,
   towers and backhaul through recovery, including new admission after moves.
3. **Compare whole services separately.** Pin the actual mesh firmware,
   settings and relay topology. Test direct, discovered and interrupted paths
   with and without IP where supported. Account for QK's 36 LoRa radios,
   independent tower timing and BLE transfers. Add a workload where a reply
   waits for the preceding decode, retaining stalled exchanges. Report original
   offers, deadline success, unfinished exchanges, worst-served users, energy
   and total transmit time per unique delivery across every radio. Separate
   first decode, durable custody and [verified endpoint receipt](qk-delivery.md).
   Require the same proof level before ranking reliability.

For a service decision, set a deadline and a minimum acceptable fraction of
complete exchanges first. Compare the highest offered rate that still meets
both, with a separate floor for weak recipients. Include rejected offers
and outage periods. Otherwise a stricter admission policy could appear to
improve delivery simply by turning away difficult traffic.
