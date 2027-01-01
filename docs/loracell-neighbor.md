# LoRaCell 2G (TDMA) · Neighbor reception of critical sensors

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

**QK-TDMA candidate · Offline experiment**  
Jonathan Yantis · MIT · [Results CSV](loracell-neighbor.csv) CC BY 4.0

One neighboring tower per cell recovered some missed SF10 alarms. **The existing 36 radios delivered 3,059 of 3,072 reports to the original tower and district collector in under 180 seconds (99.58%).** At 30 synchronized incidents per hour they delivered 11,438 of 11,520 (99.29%). Neither met 99.9%. Ordinary chat throughput changed by about a tenth of a percent at these loads.

These results use the [early control experiment](loracell-fallback.md). It assumes an admitted device can obtain a fresh, sufficiently precise timing observation and authenticated permission from a signed SF10 snapshot every ten seconds in supported cells. This capability remains unqualified. With only the existing QK timing and grant gate, three fallback copies and a neighbor delivered 3,021 reports to the original tower and 3,020 to the collector (98.31%) out of 3,072. The equivalent collector count without a neighbor was 3,019.

## Forwarding policy and chat

For critical sensors, use **staggered listening with one prompt forward per report**. It kept all scheduled chat and receipt positions and had the strongest result during frequent incidents. The cheaper option waits until the neighbor decodes the same report on a later beat. It cuts forwarding by 95% to 96% but can miss a client's only usable beat. The extra receiver at every site showed no consistent advantage.

Eight matched seeds per row use 5% independent trunk erasures. Home and collector percentages use all alarms generated in the scored hours. Weak percentages use 704 alarms at eight incidents/h and 2,640 at 30. Chat includes ordinary private messages only. Receipt completion uses all planned turns, including replies that could never start.

| Incidents/h | Listener policy | Home | Collector | Weak at collector | Forwarded/h | Chat delivered/h | Chat ≤10 s | Receipts by close |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 8 | Original, no listener | 99.38% | 99.38% | 97.30% | 0 | 12,378 | 26.39% | 95.47% |
| 8 | Staggered, no listener | 99.32% | 99.32% | 97.02% | 0 | 12,372 | 26.74% | 95.45% |
| 8 | Staggered, immediate | 99.58% | 99.58% | 98.15% | 38.47 | 12,365 | 26.35% | 95.39% |
| 8 | Staggered, wait for retry | 99.64% | 99.64% | 98.44% | 1.84 | 12,369 | 26.63% | 95.43% |
| 8 | Dedicated receiver | 99.51% | 99.51% | 97.87% | 39.88 | 12,372 | 26.15% | 95.42% |
| 30 | Original, no listener | 98.95% | 98.94% | 95.38% | 0 | 12,079 | 25.25% | 92.47% |
| 30 | Staggered, no listener | 99.02% | 99.01% | 95.68% | 0 | 12,103 | 25.55% | 92.68% |
| 30 | Staggered, immediate | 99.29% | 99.29% | 96.89% | 143.28 | 12,070 | 25.50% | 92.36% |
| 30 | Staggered, wait for retry | 99.06% | 99.06% | 95.91% | 5.06 | 12,068 | 25.28% | 92.41% |
| 30 | Dedicated receiver | 99.18% | 99.18% | 96.40% | 141.53 | 12,062 | 25.03% | 92.37% |

The difference between the two staggered forwarding policies was two alarms at eight incidents/h. At 30 incidents/h immediate forwarding delivered 26 more. Within the immediate runs, 621 unique alarms were offered to the trunk at eight incidents/h over 16 scored hours. Of those, 619 arrived back home, 24 arrived ahead of a direct copy or without one, and 11 reached the collector with no direct decode. At 30 incidents/h those counts were 2,261, 2,261, 60 and 16. These within-run counts answer a different question from subtracting totals between simulations. Even with matched seeds, the order of later random draws changes.

Compared with the original schedule, immediate forwarding changed ordinary throughput by −12.81 and −8.81 messages/h respectively. Per-seed differences ranged from −100.5 to +70.5 and −119.5 to +71.5 messages/h. Total feeder and triangle TX rose by 7.85 and 27.45 seconds per regional hour, summed across radios. Periodic sample collection was 97.36% and 97.37% with listeners. Multicast listener delivery was 99.05% and 98.68%. This supports similar performance at the offered loads. It leaves the saturation point and any small capacity penalty unresolved.

## What the listener can recover

Keep the original 180-second deadline from generation, including all queues, retries and forwarding. At eight incidents per hour the 36-radio listener missed 13 reports, all from weak clients. Twelve came from LR cells. Ten never transmitted in an SF10 fallback position and three transmitted but failed to reach home. Eleven of the thirteen had no ordinary beat with both timing and a valid grant while live. The control experiment provides a separate way to qualify. A missing SF10 transmission alone does not identify its cause or exclude an attempt on another profile.

| Incidents/h | Misses allowed | Actual misses | No SF10 attempt among misses | Misses after an isolated SF10 attempt | Optimistic ceiling on the same transmissions |
|---:|---:|---:|---:|---:|---:|
| 8 | 3 | 13 | 10 | 3 | 99.674% |
| 30 | 11 | 82 | 79 | 3 | 99.314% |

The ceiling keeps every success and grants instant, perfect delivery to any missing report that had an uncollided SF10 attempt. It applies only to the given traces. Even perfect receivers would need **at least seven more reports to transmit** in the first case and **68 more** in the second. The original schedule without listeners also falls short under this assumption, at 99.707% and 99.149%. The next experiment should measure whether weak clients can get fresh authorization earlier, especially in LR cells. Preserve the timing, admission and expiry checks.

## How a report travels

The [regional model](loracell-regional-baseline.md) has six SR, twelve MR and six LR cells. Each of three MR hubs serves clients and four feeder lanes across four radios and has an isolated SF9 radio for the triangle. The remaining 21 towers share a single radio between clients and SF7 feeder traffic. Towers have their own PPS. All inter-site traffic uses scheduled LoRa. Wi-Fi is local to a tower.

1. Reuse the second path from each client's original same-class pair of catchments, including clients moved by the initial balancing pass. Check the original power for every client. Keep both median paths, zero added link margin, the same 1,296 clients and two authorized priority clients per cell. Use the original 3 dB uplink asymmetry, 4 dB standard deviation for slow and fast fading, 12 dB notch on 1/32 of draws, and 10% residual uplink loss. The default correlation of slow fades across towers is 0.5. Fast noise is independent. No additional coverage sites are invented.
2. The paired sites know each other's fallback times and keyed hopping positions. One uses the original three shared positions. The other puts its three positions in gaps, so each site can tune to the transmitting cell's center without abandoning its own traffic. Block all local access, maps, receipt returns and SF7 feeder turns. Each 64-byte SF10/BW500 copy costs 209.408 ms plus a 30 ms guard. The added listening reservation per tower is 258.56 seconds per hour, including empty windows. Clients send the same blind repetitions. Simultaneous claims in one slot collide at both receivers.
3. A listener forwards a unique report once without knowing the original tower's decode result. The simulation charges 80 bytes for the sealed 64-byte record and routing metadata inside the 216-byte trunk packet with 52 bytes of headers. It competes for the existing priority position, bounded queues, custody retries and reverse status. A report can traverse the listener's hub, the triangle and the original tower's hub. Passing a collector on this path earns no credit.
4. The original tower accepts the first timely copy and sends the ordinary 24-byte sensor record to its district collector once. A hub can be its own collector. Later duplicates do not generate new uploads. A forwarded copy does not magically cancel client retries. Sensor reports have no endpoint receipt. Private chat retains its full receipt policy. Message identity, authentication and duplicate filtering are modeled logically. A wire implementation would need a stable authenticated report identifier across hops and retries.

## Sensitivity and data fields

* With immediate forwarding, the three slow-fade correlations 0, 0.5 and 0.9 yielded 99.51%, 99.58% and 99.71% at eight incidents/h. Only six reports separate the extremes. The default case ranged from 98.18% to 100% by seed. The ordering gives little evidence about the effect of correlation. No case reached 99.9%.
* Raising trunk erasures to 15% delivered 3,061 to the tower and 3,060 to the collector. A four-seed burst with both alarms in each cell synchronized delivered 1,529/1,536 (99.54%) compared with 1,520/1,536 (98.96%) without listeners. The burst retained both reports and all urgent chat.
* The dedicated variant adds 24 receivers for 60 radios total and keeps the original simultaneous windows. It charges the co-located Wi-Fi transfer and skips diversity credit on equal paired hopping centers. A second control packet in MR and LR with these receivers delivered 3,061/3,072 (99.64%) while raising regional control snapshot TX from 997 to 1,808 seconds/h. Additional receivers and control traffic still leave clients that never transmit.

CSV modes in table order are `off`, `aligned`, `stagger`, `retry` and `extra`. The `aligned` control uses exactly the staggered transmit calendar without forwarding. Policy `early` uses the signed snapshot, `triple` uses ordinary timing, `dual` adds a second MR/LR snapshot and `pair-early` synchronizes two reports per site. `out_home` and `alarm_180` distinguish original tower from final collector. The four mutually exclusive loss counts are `silent` (no fallback attempt), `collision_only`, `miss_air` (at least one isolated attempt, no timely home arrival) and `miss_core` (home only). The `relayed`, `relay_home`, `peer_first` and `via_only` fields refer to the scored cohort. Forwarding rates per hour, listen time, radio airtime, same-center skips and collisions include warm-up and follow-up.

## Reproduction

The [simulator](../tools/loracell_neighbor.py) uses the existing busy traffic with 25,920 periodic samples/h, multicast and a target of 12,852 ordinary private turns/h. Each synchronized incident adds one alarm and one urgent private message per cell. Across 20 cases there are 152 four-hour trials. Score the middle two hours of each trial and account for airtime over all four. The same client population, offered conversations and underlying slow paths are paired by seed. Packet draws, queueing and replies can diverge. Repeated incidents on the same links are correlated. These are synthetic results, with the regional model's isolation assumptions. They do not establish hardware timing, co-site blocking, regulatory compliance or a field service level.

Use Python 3 from the repository root with a fresh cache.

```sh
runs=$(mktemp -d)
python3 -B tools/loracell_neighbor.py --study --workers 6 --cache "$runs" > /tmp/loracell-neighbor.csv
python3 -B tools/loracell_neighbor.py --study --per-seed --cache "$runs" > /tmp/loracell-neighbor-seeds.csv
python3 -B tools/loracell_neighbor.py --mode stagger --episodes 30 --loss 5 --seeds 1710
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
shasum -a 256 -c docs/qk-cell-v1.sha256
```

The [tests](../tools/test_qk_neighbor.py) check all 18 beat shapes, the multi-hop return path, expiry, loss, duplicate suppression and periodic sample accounting. The study is separate from [frozen v1](qk-cell-v1.md).
