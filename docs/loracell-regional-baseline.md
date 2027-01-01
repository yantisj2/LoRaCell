# LoRaCell 2G (TDMA) · Regional baseline

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

**QK-TDMA candidate standard · Offline regional study**  
Jonathan Yantis · MIT · [Simulation data](loracell-regional-baseline.csv) CC BY 4.0

LoRaCell 2G brings scheduled service to LoRa where there’s no internet. On a busy ALOHA mesh, transmissions can overlap and retries add more traffic. QK-TDMA gives sensors regular turns and towers scheduled opportunities to forward messages. A private message can travel across the region and bring back a receipt from the receiving radio. Start with a single tower for local chat and weather reports, then link towers over LoRa as coverage grows.

The reliability benefit is a design goal. The study below compares LoRaCell layouts. It does not establish an over-the-air advantage over any deployed mesh. The [earlier single-channel comparison](qk-star.md#single-channel-comparison) stops at the tower and uses different loads and channel widths. [Frozen QK Cell v1](qk-cell-v1.md) remains a separate reference.

## A 24-cell starting point

Use **three districts of eight serving cells**. Each district has two SR, four MR and two LR cells. One MR doubles as a hub. Its four radios share feeder appointments, including the client radio when free. A fifth radio handles the regional SF9 triangle. The other seven cells have one radio each. That totals 36 LoRa radios. Use the two feeder turns every beat for each busy SR spoke and rotate the other two lanes among the remaining five spokes. Collect readings at the district hub. All towers require their own PPS. Only co-located boards use local Wi-Fi.

A private post starts at a client, passes through its serving tower, and reaches another client by tower downlink. A same-cell exchange still needs both links. Across districts the longest path has two client links and three trunk hops in each direction. **Each received private post generates a separate endpoint receipt.** Only a return decoded at the original sender counts as confirmed. A hop ACK, arrival at a tower or a human reply earns no receipt credit. Sensors and multicast generate no such receipts.

At ordinary load, 1,296 clients produced 50,268 planned private turns across six scored regional hours. Of those, 49,840 arrived and 49,788 received a return confirmation inside the conversation window. The 428 missing deliveries include turns that could never start. Another 52 arrived without a confirmation before the deadline. This is simulated delivery to a radio. It does not show that someone read the message.

| 24-cell result | Fraction of applicable offers |
|---|---:|
| Message received by 10 s / 60 s | 51.78% / 91.77% |
| Receipt back by 10 s / 60 s | 7.37% / 82.20% |
| Delivered / confirmed by expiry | 99.15% / 99.05% |
| All six posts delivered / all six confirmed | 98.73% / 98.31% |
| All six individually within 10 s | 5.31% |
| First message / subsequent replies within 10 s | 37.41% / 54.65% |
| Local / inter-cell messages within 10 s | 60.38% / 11.05% |
| Same district between cells / across districts within 10 s | 17.67% / 8.29% |
| Local / inter-cell replies within 10 s | 63.68% / 11.90% |
| Local / inter-cell messages by 60 s | 93.83% / 82.04% |
| Initially weak recipient delivered / receipt returned | 97.23% / 97.13% |

The median reached 10 seconds, with 90% of planned messages received by 53 seconds. The 10-second share ranged from 51.23% to 52.07% across the three seeds. A typical local conversation and a cross-district exchange have very different waits. Originating SR / MR / LR posts reached the ten-second target 58.05% / 21.94% / 6.90% of the time. These populations have different rates and destinations. For inter-cell deliveries the mean time spent on the backhaul alone was 12.95 s. Only 48.07% of delivered inter-cell posts cleared the trunk in 10 seconds. The two client links still have to fit.

**Sensors and groups** · Of 155,520 generated samples, 153,111 reached the collector (98.45%) and 126,055 arrived within three minutes of sampling (81.05%). That's about 25,519 received readings per regional hour. The 1,986 group publications created 23,820 destination-tower obligations. Of these 23,717 arrived (99.57%). Listeners decoded 340,987 of 344,638 intended receptions (98.94%). Regional chat, event groups and weather reached 98.95%, 98.93% and 98.91% respectively. A successful group transfer to the tower cannot guarantee all subscribed clients heard it.

**Airtime** · The highest observed site total was 499 TX seconds over a rolling hour plus one beat. Across the network, feeder and triangle transmissions cost 939 and 568 TX seconds/h, tower control 2,212, downlinks 2,404 and clients 2,392. Sums include concurrent transmissions, retries and both directions of each private exchange. They exclude the timing carrier, listening, guards and Wi-Fi. Spare transmitter seconds do not guarantee an available receive turn, channel or listening client.

## How the network grows

The same access experiment (`expanded`) and 5% independent trunk loss apply throughout the following tables. Cells are added in sets of one SR, two MR and one LR. The target mix adds 1,380 planned private turns/h and 4,320 readings/h per set. The scaling rows keep five radios per hub, even where smaller hubs might suffice. The hub count is included in the cell count.

| Cells | Clients | Radios | Planned posts/h | By 10 s | Inter-cell by 10 s | By 60 s | Receipt by expiry | Readings received |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 | 432 | 20 | 2,760 | 53.05% | 19.66% | 92.73% | 98.91% | 98.61% |
| 12 | 648 | 24 | 4,140 | 52.51% | 16.71% | 92.44% | 99.22% | 98.28% |
| 16 | 864 | 28 | 5,520 | 52.37% | 15.30% | 92.06% | 99.02% | 98.29% |
| 20 | 1,080 | 32 | 6,900 | 51.68% | 12.68% | 91.87% | 99.23% | 98.39% |
| 24 | 1,296 | 36 | 8,280 | 51.78% | 11.05% | 91.77% | 99.05% | 98.45% |

Local demand dominates. At 24 cells only 8,766 of 50,268 planned turns cross cells. That masks deterioration in regional speed. With 15% trunk erasures at 24 cells, 6.57% of inter-cell messages landed in ten seconds. Overall delivery within one minute held at 90.49%. The small changes in eventual confirmation between runs do not establish a loss advantage.

## Buying radios where they help

These rows use identical populations, subscriptions, offered conversations and the expanded access schedule at 24 cells. Shared hubs use all their radios for feeders during scheduled turns. An isolated triangle interface adds four regional turn pairs per beat to the two already present. Feeder turns are equal per spoke unless marked weighted.

| Topology | Radios | Inter-cell by 10 s | Inter-cell by 60 s | Inter-cell receipts by expiry | Samples collected |
|---|---:|---:|---:|---:|---:|
| One four-radio star, 23 spokes | 27 | 4.06% | 77.83% | 97.87% | 74.81% |
| Three one-radio hubs | 24 | 0.15% | 13.92% | 68.02% | 37.33% |
| Three two-radio hubs | 27 | 1.29% | 62.97% | 98.15% | 67.77% |
| Three three-radio hubs | 30 | 3.63% | 74.60% | 98.24% | 81.94% |
| Three four-radio hubs | 33 | 5.85% | 77.04% | 97.92% | 96.76% |
| Three four-radio hubs, weighted | 33 | 7.83% | 77.20% | 98.13% | 98.49% |
| Three feeder radios + one isolated regional per hub | 33 | 4.52% | 79.32% | 98.25% | 82.07% |
| Four feeder radios + one isolated regional per hub | 36 | 8.15% | 82.01% | 97.99% | 96.74% |
| Four feeder radios + one isolated regional per hub, weighted | 36 | 11.05% | 82.04% | 98.06% | 98.45% |
| Dual-radio spokes and three radios per hub | 51 | 7.73% | 82.36% | 98.16% | 98.48% |

For mostly local service the **33-radio weighted layout** is an economical option. Replacing a feeder lane with a triangle radio at that cost hurts sample collection. If conversations frequently cross districts, retain the feeder lanes and add one radio to each hub. The 51-radio alternative uses six feeder rounds each beat but allocates them evenly. Its advantage varies with the traffic mix.

### When more people talk across cells

Hold the volume at 8,280 planned posts/h and change local shares from 90 / 50 / 10% to 50 / 30 / 10% in SR / MR / LR. Keep all private receipts, multicast and samples. A fixed weight based on the busier SR sites relieves their queues without a dynamic allocation protocol.

| Alternative | Inter-cell by 60 s | Inter-cell receipts by expiry | Readings collected | Multicast to listeners |
|---|---:|---:|---:|---:|
| 33 radios, weighted shared hubs | 23.47% | 41.33% | 98.50% | 92.26% |
| 36 radios, equal feeder turns | 18.70% | 98.52% | 59.19% | 99.17% |
| 36 radios, weighted feeder turns | 86.71% | 98.65% | 93.44% | 99.10% |
| 51 radios, dedicated spokes | 84.81% | 98.85% | 79.82% | 99.07% |

The best compromise here still loses roughly 1 in 15 sensor reports. For sensor-critical areas, keep raw readings closer to their source or reduce admitted load. In the ordinary 36-radio weighted case with the six-position SR downlink (`lean`), one regional sink collected 56.23% of readings compared with 98.49% for three district sinks. A collector has to be an acceptable application destination for that saving to count.

## Returning every receipt

The same 36-radio weighted topology lets us isolate changes to client access. Every row includes the complete receipt path. A conversation can continue after a recipient decodes a post, even if its receipt is still pending.

| Access experiment | Message by 10 s | Message by 60 s | Receipt by expiry | Readings collected |
|---|---:|---:|---:|---:|
| Normal contention for receipts (`short`) | 27.64% | 71.68% | 98.93% | 98.29% |
| Scheduled receipt turns (`returns`) | 44.64% | 87.79% | 98.91% | 98.49% |
| Also limit blind repeats for strong awake receivers (`economy`) | 45.19% | 87.98% | 99.03% | 98.55% |
| Add early feedback and retry policy (`lean`) | 49.24% | 88.35% | 99.08% | 98.49% |
| Two more SR downlinks (`expanded`) | 51.78% | 91.77% | 99.05% | 98.45% |
| Expanded with every client awake each beat | 54.91% | 92.49% | 99.16% | 98.47% |

The scheduled return is the largest gain. Each downlink position and object index identifies a short return position in the next beat. Only a device that decoded the object and has valid admission, timing and grant can send. The one-time opportunity consumes a 48-byte client uplink at SF8 / SF9 / SF10 by cell type. An unsuccessful return falls back to the ordinary private queue. A receipt never requests a receipt. Ordinary transmissions conservatively use a full private slot on access and a 48-byte trunk record.

The compact grant charges two bitmap bytes in SR and one in MR or LR. The expanded format charges another SR count byte. This assumes space inside periodic full grants. As in the access baseline, the model resolves the prior uplink outcome at the next beat. It does not simulate ambiguity if the transmitter misses its custody confirmation. Reserve the return by position, suppress duplicated delivery by message ID and verify the receipt binding at the original endpoint. Commit, reboot and missed-confirmation behavior still need testing.

Return positions overlap **other cell classes** using separate channels. The expanded schedule puts two additional 128.432 ms downlink positions into the time occupied by another cell's 300.848 ms LR fallback. It retains that fallback and all sensor positions. A client may need to check up to eight SR downlink positions per beat, up from six. This assumes enough RF isolation and separate hopping resources. The gain cannot be counted in a single shared collision domain.

## Load limits

The 36-radio weighted layout with expanded access shows a clear rise in delay while final receipt rates still look healthy. A **planning point near 1,150 SR posts/h** left more margin than 1,350. This is a regional workload recommendation, not an isolated SR capacity limit. At 1,800 per SR the slowest tenth of turns waited around ten minutes or more. Additional radios on the trunk alone will not clear those client queues.

| Planned posts per SR / MR / LR per hour | Regional posts/h | By 10 s | By 60 s | Receipt by 60 s | Receipt by expiry | 90th percentile |
|---|---:|---:|---:|---:|---:|---:|
| 576 / 48 / 18 | 4,140 | 59.45% | 95.54% | 88.55% | 99.25% | 37 s |
| 1,152 / 96 / 36 | 8,280 | 51.78% | 91.77% | 82.20% | 99.05% | 53 s |
| 1,350 / 108 / 42 | 9,648 | 47.83% | 88.50% | 77.44% | 98.97% | 68 s |
| 1,500 / 120 / 45 | 10,710 | 41.85% | 80.91% | 68.09% | 98.98% | 110 s |
| 1,650 / 132 / 51 | 11,790 | 35.21% | 68.43% | 54.68% | 98.32% | 210 s |
| 1,800 / 144 / 54 | 12,852 | 27.17% | 51.31% | 39.60% | 95.07% | 607 s |

## Reading and reproducing the study

The [simulator](../tools/loracell_regional_baseline.py) couples the [client scheduler](../tools/qk_reply.py) to [LoRa forwarding](../tools/qk_star.py) on one event calendar. It uses generated device traffic and synthetic RF conditions. The study contains 157 scenarios × three seeds × four hours, or 1,884 simulated regional hours. The same seeds preserve planned conversations and group populations across comparable layouts. Arrival times after the first post, actual attempts, fading draws and receipt counts can diverge. Differences of tenths of a percentage point are weak evidence.

* Each set of four serving cells has 96 / 48 / 48 / 24 enrolled clients. Devices sample every three minutes. The model retains the earlier balanced placement, path loss, synthetic obstructions, strong and weak populations, 30-second standby, 90/180-second promotion, early uplink feedback where specified, six missed grants per half-hour for weak clients, compact grants and full schedules every minute. Multicast subscribers are active. Each cell is independently PPS-backed.
* Score openers in the middle two hours. All six planned turns count even if a reply never starts. A reply waits for the preceding decode and a 5–90 s human pause. It does not wait for the receipt. The observation window for a dialogue closes one hour after the opener. Delay for a post and its receipt both start at that post's submission. The observed 8,378 planned turns/h in the main cohort differ slightly from the 8,280/h target because opener times are random. Hourly counts in the CSV refer to that cohort, not a throughput maximum. Quantiles round up to seconds and retain missed turns in the denominator. Blank fields have no applicable population or an unreached quantile.
* The full run measures airtime, transport failures and queue pressure. The scored interval measures cohorts of posts, publications and readings. The three-minute freshness clock begins at sampling. A decoded reading has a further 180 s of forwarding lifetime. The `sensor` workload reduces chat rates to 115 / 58 / 29 while keeping every device sampling. A tower branch counts once, including a subscribed source tower. Listener counts exclude the publisher. The access model allows gap repair and repeated broadcasts. No multicast subscriber generates an application receipt.
* The network uses stable shortest paths and sealed objects with modeled successful authentication. The simulator assumes correct receipt binding, admission, deduplication and routing. It has no internet or BLE path. Each tower has one local Wi-Fi AP with its other boards within 1 m, 3 ms exchanges, 0.1% failure probability and up to two retries. The 216 B trunk envelope includes 52 B of headers and protection. At most three 48 B private, receipt or multicast records, six 24 B sensor records or a mixture fit. Use an eight-parcel selective ACK window, four status opportunities, a 20 s retry interval and a 256-record queue per direction with sensor admission closed at 248.
* Shared feeders have two SF7 turn pairs per participating hub radio in each ten-second beat. Three hubs form one shared SF9 triangle with two pairs total, or six with an isolated interface at each hub. The single-star case assumes every spoke qualifies for SF7 in all four pairs. In the dual-radio case each spoke has a dedicated backhaul radio, while each hub uses two dedicated lanes and a separate access radio. The dedicated lanes time-share feeder and triangle traffic.
* Tests cover radio conflicts, maximum per-center trunk airtime in a beat, reverse paths, local operation during complete trunk loss and matching populations. An RF plan still has to demonstrate actual carrier and access coexistence, hopping, receiver blocking at the same tower, adequate isolation across districts, and usable SF7 links. Extra towers and channels cannot be assumed independent in the field. The exact grant format, regulatory compliance, loss bursts on the trunk, roaming, failure recovery, time precision, battery draw and hardware memory limits remain separate checks. No firmware or target was changed.

Run from the repository root with Python 3. Use a fresh trial directory each time the model changes.

```sh
runs=$(mktemp -d)
python3 -B tools/loracell_regional_baseline.py --study --workers 6 --cache "$runs" > /tmp/loracell-regional-baseline.csv
python3 -B tools/loracell_regional_baseline.py --cells 24 --plan weighted --access expanded --work regional --workers 3
python3 -B tools/loracell_regional_baseline.py --cells 12 --plan shared2 --access short --seeds 1710
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
shasum -a 256 -c docs/qk-cell-v1.sha256
```
