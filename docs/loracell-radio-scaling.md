# LoRaCell 2G (TDMA) · Radio capacity at existing sites

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

Jonathan Yantis · Offline QK-TDMA candidate study · Code MIT · Simulation data CC BY 4.0

[Explore the scenarios](../sites/loracell/public/index.html) · [Reproduce the tables](../sites/loracell/PUBLISH.md) · [Two venues](loracell-venues.csv) · [36 sites](loracell-passes.csv) · [24 sites](loracell-stories.csv)

**Give a busy site enough client radios first. Then check how often the radio to the other site can transmit.** At two busy venues, four client radios plus one backhaul radio at each end confirmed 9,546 private messages per hour when the backhaul could use three two-way exchanges per ten seconds. When only one exchange was available, the same radios confirmed 7,212 per hour. Three parallel backhaul radios with one exchange each restored 9,545 per hour. The trade is extra airtime on one link versus more radios and channels.

These are scenario results at a specified load. They establish neither maximum throughput nor performance on hardware. Each tower uses its own PPS. Local IP over Wi-Fi connects radios at the same site. Every inter-site link uses LoRa, with no internet service.

## Two crowded venues

[Simulator](../tools/loracell_site.py) · [Per-seed results](loracell-venues-seeds.csv)

Each venue has 96 clients. The four-hour traffic generator targets 4,800 ordinary DMs per hour per venue, with 70% within the venue. Over the eight paired runs, 6,709 planned messages per scored hour stayed at their venue and 2,888 crossed the link. Each client also offers 20 sensor readings per hour. The region has 16 urgent messages and 16 alarms per hour, plus regional, event and weather posts. These additional loads consume capacity but earn no ordinary DM credit.

| Radios at each site | Exchanges per link per 10 s | Local receipts/h | Between venues/h | All receipts/h | Confirmed | Local delivery ≤10 s | Group reach ≤60 s |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 cell + 1 backhaul | 1 | 1,663 | 420 | 2,083 | 21.71% | 2.32% | 2.06% |
| 2 cells + 1 backhaul | 1 | 5,943 | 449 | 6,392 | 66.60% | 26.28% | 21.64% |
| 4 cells + 1 backhaul | 1 | 6,692 | 520 | 7,212 | 75.15% | 67.87% | 46.33% |
| 4 cells + 3 backhaul | 1 | 6,675 | 2,870 | 9,545 | 99.46% | 60.69% | 71.10% |
| 4 cells + 1 backhaul | 3 | 6,680 | 2,866 | 9,546 | 99.47% | 61.59% | 60.10% |
| 4 cells + 1 backhaul | 6 | 6,676 | 2,870 | 9,546 | 99.47% | 61.08% | 88.77% |
| MeshCore US, 1 repeater | — | 6,615 | 97 | 6,712 | 69.94% | 98.30% | 54.78% |
| Meshtastic MediumFast, 1 repeater | — | 6,358 | 0 | 6,358 | 66.25% | 6.48% | 12.29% |
| Meshtastic LongFast, 1 repeater | — | 1,132 | 0 | 1,132 | 11.79% | 1.00% | 2.55% |

All rates round independently. The one-exchange constraint represents a link with limited scheduled time. The experiment reserves the rest of the calendar and does not generate unrelated traffic on that radio. At 216 bytes per parcel, 52 bytes of envelope and 48 per ordinary DM or receipt, one exchange per beat carries at most 1,080 such objects per hour **in each direction** before losses, group traffic and retries. Each confirmed inter-site message needs traffic in both directions. A single lane cannot clear this offered load with one exchange. Every parallel link requires a radio at both ends.

Local conversations between clients of separate cells use the local IP network, leaving the inter-site link free. With four access radios and three parallel backhaul radios, 5,058 confirmed DMs per hour took this local path. The model splits clients evenly and holds assignments fixed. A busy cell can still queue. With two access radios, opening three links raised inter-site receipts but reduced local confirmations from 5,943 to 4,839 per hour. More incoming traffic and unlocked replies compete for the same client slots.

The four-cell, three-link configuration confirmed 98.78–99.75% across seeds and all six receipts in 98.80% of conversations. It collected 98.98% of routine readings. Doubling both clients and demand to 192 clients per venue and about 19,276 planned DMs per network hour reduced DM confirmation to 61.14%. Two exchanges per link raised that to 68.23%. A fourth link at that cadence yielded 68.22%. More backhaul alone did little at this point.

The mesh models have a single shared channel, direct local peers and one warm path through both repeaters for remote traffic. Both Meshtastic presets had zero cross-site receipts in the heavy case. In a lighter control with 24 clients per site and about 596 planned messages per hour, MediumFast returned 140 cross-site receipts per hour and LongFast returned 80. The severe loss under saturation depends on the hidden-terminal and retry model. MeshCore delivered local DMs substantially faster at the heavy load. The simulations compare deployment options with different radio counts and spectrum reuse. They cannot isolate the effect of the protocol alone.

### Local IP and channel coordination

The [two-site model](../tools/loracell_site.py) uses one SR access calendar per cell with unique client assignments. Within a site, a transfer costs 3 ms on the shared Wi-Fi bus with 0.1% independent loss, up to two retries and a deadline. A message going to another venue selects the next parallel queue in rotation. The local bus stages each outgoing and received parcel. A regional post branches once per destination venue before local distribution. Each LoRa link uses SF9 with 9% independent erasure and the existing custody and retransmission logic. The two-site experiment disables cooperative reception by neighboring towers.

The channel check is a schedule feasibility test over the [32 logical centers](../tools/qk_dwell.py). For any 400 ms interval, an access window that fits inside it uses one of eight positions. A window that crosses the boundary gets a different position for its full duration. The plan reserves up to eight crossing access positions and four backhaul positions. A backhaul radio has at most one start in each interval. Positions advance together through a permutation of the centers. The preceding interval’s crossing positions map to the twelve unused positions in the next interval. The test enumerates the wraparound as well. Four access cells per site and four links use all 32 reserved positions in this conservative check.

This establishes distinct logical centers for concurrent scheduled windows across these two sites, assuming bursts no longer than 400 ms. The radio simulation retains ordinary in-cell contention and RF losses. It does not simulate analog filters, receive blocking, intermodulation, oscillator error, adjacent-channel leakage or unrelated transmitters. This check does not certify rolling dwell, band plans or regulatory compliance. The 24- and 36-site experiments assume spatial reuse and do not extend this two-site separation proof. A co-located transmit/receive isolation test is necessary before counting on parallel radios.

## Two valleys with 36 existing sites

[Simulator](../tools/loracell_pass.py) · [Per-seed results](loracell-passes-seeds.csv)

Each side has three hilltops in a triangle and 15 smaller sites. The main layout gives the western hilltops 9, 4 and 2 smaller sites and the eastern hilltops 8, 4 and 3. One town in each district carries more traffic. Crossing links lose 9% of frames, other backbone links 3%. Smaller site links retain the [tier study’s placement losses and intermittent fades](loracell-tiers.md). Each crossing joins a different pair of hilltops. Both can fit in the existing schedule of disjoint pairs. No adaptation to transient traffic or rerouting around failures is assumed.

With both passes open, the 624 clients planned 5,969 ordinary DMs per hour, including 1,856 between valleys. There were also 12,480 routine reports per hour. The results count each planned DM once, regardless of the number of relays used.

| Cumulative radio deployment | Radios | Local receipts/h | Between sites/h | Across valleys/h | All receipts/h | Readings collected |
|---|---:|---:|---:|---:|---:|---:|
| One at every site | 36 | 2,749 | 564 | 121 | 3,312 | 83.50% |
| Second at all six hilltops | 42 | 2,747 | 827 | 461 | 3,574 | 82.83% |
| Third at four busy hilltops | 46 | 2,745 | 1,299 | 737 | 4,043 | 89.31% |
| Second at their four busy towns | 50 | 2,739 | 3,198 | 1,845 | 5,937 | 97.95% |

Cross-valley receipts are a subset of inter-site receipts. A single radio shares access, feeder and backbone time. One rotating pair per beat gives each backbone link an exchange every 30 seconds. A dedicated backbone radio allows six rounds per beat and two exchanges per link. A third hilltop radio adds a second feeder lane. With the matching town radio, three SF9 feeder pairs per beat supplement the shared SF7 turns. These upgrades serve the same one cell per site. Only the two-venue study splits a site into multiple client cells.

One mountain crossing exposed a multicast bottleneck. Adding town radios increased private confirmations from 4,041 to 5,934 per hour while one-minute group reach fell from about 97 to 79 of 155 subscribers. A second crossing brought the 50-radio layout to 114 listeners. With the same radios and both crossings, assigning five smaller sites to every hilltop confirmed 96.45% of DMs. Assigning 12, 2, 1 and 11, 3, 1 confirmed 99.46%, but reached only 62.75% of listeners within a minute. The uneven middle layout also confirmed 99.46% and reached 73.58%. Equal site counts leave two less-equipped hilltops carrying five sites each. Moving a leaf changes its parent, not its RF tier. The group membership of each district and the random group start times can change with this redistribution.

## Repeater overlap and duplicate delivery

[Updated comparison model](../tools/loracell_overlap.py) · [24-site generator](../tools/loracell_stories.py) · [24-site trials](loracell-stories-seeds.csv) · [Earlier comparison assumptions](loracell-pipeline.md)

The opening comparisons reuse the original workload, PHY estimates and receipt definition. The earlier pipeline tables keep their original model. Each scored trial uses a one-hour warm-up, two hours of conversation openers, then one hour to finish. Replies follow a successful decode and a human pause. The deadline is one hour after the opener. A lost message can block later replies. Those replies stay in the denominator. Only the first delivery and first returning endpoint receipt count. No group recipient sends a personal receipt.

* [MeshCore forwarding](https://github.com/meshcore-dev/MeshCore/blob/main/src/Mesh.cpp) distinguishes a named next hop from a flood. The [repeater](https://github.com/meshcore-dev/MeshCore/blob/main/examples/simple_repeater/MyMesh.cpp) randomizes their delays differently. The simulation uses the respective airtime factors, a per-flood seen set and three application attempts on warm direct routes. [Chat retries](https://github.com/meshcore-dev/MeshCore/blob/main/src/helpers/BaseChatMesh.cpp) can use distinct attempt numbers. The estimator does not emulate hash collisions, optional extra ACKs, cache eviction or path discovery.
* [Meshtastic routing](https://meshtastic.org/docs/overview/mesh-algo/) combines learned paths and flooding. The [flood router](https://github.com/meshtastic/firmware/blob/develop/src/mesh/FloodingRouter.cpp) distinguishes router and client cancellation. The [next-hop router](https://github.com/meshtastic/firmware/blob/develop/src/mesh/NextHopRouter.cpp) can retry and fall back to a flood. The [reliable router](https://github.com/meshtastic/firmware/blob/develop/src/mesh/ReliableRouter.cpp) supports reliable DM acknowledgments. The model allows five source attempts for a DM and its receipt, three for an intermediate learned hop and a final local control ACK. An overheard relay can stop retries without earning delivery credit. Timing uses link classes and a simplified busy-channel delay. Exact firmware timers, queue limits, path learning and capture are outside the model.
* In the 24- and 36-site regions, each client independently has a one-third chance of another possible receiver, with 25% additional erasure on that path. In the 36-site model this shortcut stays in its valley. Alternate reception affects contention, flooding and fallback. A warm direct packet does not enlist every repeater that hears it. Diagnostic estimates of unrelated direct receptions use a separate random stream and cannot alter delivery. The two-venue stress test confines client reception to the local venue.
* With two passes, MeshCore generated 6,092 regional relay sends over 16 scored hours. Of those, 505 found neither a new relay nor a new intended listener. Listeners decoded 6,670 extra copies of posts they had heard. Another 2,034 first deliveries followed a missed opportunity. These are different units. A send can reach several people. They do not establish that disabling repeats would cost exactly that many deliveries.
* The sensitivity rows remove alternate receivers, give all repeaters perfect busy-channel sensing, or let every Meshtastic repeater behave as a router. Perfect sensing can replace collisions with lengthy deferrals. For the two-pass case, MeshCore cross-valley receipts moved from 4.07% to 16.19% under ideal sensing, while one-minute group reach fell from 34.69% to 4.33%. The model is sensitive to the offered load, retry policy, queueing and RF geometry. The [independent assessment](qk-independent-review.md) explains why packets heard at one observer cannot establish network-wide delivery.

Each configuration uses eight paired seeds and 16 scored hours. Counts of retries and radio work cover the full four hours per run. Listener repeats, later first deliveries, nonproductive regional sends and regional relay sends use scored regional posts. Results are simulations of selected operating conditions, with no hardware acceptance or field claims.
