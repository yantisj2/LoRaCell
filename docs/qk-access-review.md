# What the QK Cell v1 schedule buys

Offline comparison · Jonathan Yantis · MIT · Derived data CC BY 4.0

**The busiest short-range cells still rely on contention.** In eight busy populations, 259,770 of 591,934 shared SR uplink attempts collided. The access lease count fell to zero transmitted leased packets. Many packets were recovered later, but speed and client airtime suffered. See the [independent conversation review](qk-independent-review.md) for the end-to-end effect.

## Where the hour goes

The [frozen schedule](qk-cell-v1.md) reserves 535.225 seconds per hour at the beginning of beats across one serialized MR–LR–SR branch. That is **14.87% of the branch timeline**, including 272.425 seconds of maximum signed grant windows, 165.6 seconds of timing allowance and 97.2 seconds of grant guards. Relay turns occupy another 703.964 seconds, or 19.55%, even when some turns are silent. These windows reserve calendar time. Summing actual RF transmission durations across different sites answers a different question.

| Resident cell | Grant, page and management TX, s/h | Share of site TX | All site TX, s/h | Scheduled uplink decode | Shared uplink decode | Shared attempts in collisions |
|---|---:|---:|---:|---:|---:|---:|
| SR | 76.0 | 35.0% | 217.3 | 86.2% | 63.9% | 27.3% |
| MR | 65.6 | 44.8% | 146.3 | 86.9% | 59.0% | 29.0% |
| LR | 117.2 | 33.4% | 350.6 | 86.5% | 63.6% | 22.6% |

Control includes signed grants, periodic pages and simulated management records. It excludes relay headers, data-plane retries, client transmissions, BLE and the QK carrier. Site TX includes relay traffic. Both are averaged over four hours here. The original tower throughput report uses the middle two hours. Scheduled uplinks include primaries and exclusive recovery. Shared uplinks include open positions and contended fallback. These rates condition on an actual transmission. Clients blocked by a missed grant have no attempt in this denominator. The groups have different workloads and RF profiles. Their difference cannot be interpreted as the causal benefit of switching access methods.

## The SR crowd rule

| Same six SR sites × eight populations × four hours | Leased TX | Shared TX | Shared collision fraction | Colliding client TX seconds/site-hour | Private by 10 s |
|---|---:|---:|---:|---:|---:|
| Four SR talkers per site | 281,826 | 15,908 | 2.35% | 0.13 | 81.84% |
| All residents eligible, same nominal volume | 30 | 333,830 | 27.27% | 27.35 | 54.53% |
| All residents eligible, 50% more private demand | 0 | 591,934 | 43.88% | 83.69 | 43.22% |

The [first crowd check](../tools/qk_conversations.py) opens all SR positions after more than six distinct recent successful senders in four beats. The [second check](../tools/qk_slots.py) clears remaining assignments above nine in twelve beats. Busy collision fractions ranged from 42.66% to 44.78% across seeds. More successful participants can therefore change the service mode. Collisions count attempted packets, including repeats and repair requests. Summed client transmit seconds include overlapping radios. A collision is not a lost original message.

Group experience has a similar denominator problem. Resident regional reception was 99.36% by listener and post. Only **7,091 of 7,866 listener-hours (90.15%)** received every regional post intended for that listener in the model's complete observation hours. The listener-hour calculation groups posts by submission hour and allows later reception. It does not impose a one-hour wall-clock boundary on arrival.

## When can ALOHA win?

The following calculation isolates **one access attempt**, independent of the frozen simulation. It is a reference curve for one receiver, one effective collision channel and equal-length packets. It does not emulate MeshCore or Meshtastic. For Poisson start rate λ, packet duration T and slot duration S, the probability that no other attempt starts in the vulnerable interval is exp(−2λT) for pure ALOHA and exp(−λS) for slotted ALOHA. See [Polonelli et al., sections 2 and 7](https://www.mdpi.com/1424-8220/19/4/838).

Assume 40-byte packets, the model's 500 kHz airtime function, a 30 ms guard on slots, 90% success without overlap and a 5% chance of missing permission for a collision-free reserved turn. Give slotted contention perfect synchronization. Assume a reservation is available in time and omit retries, capture, other traffic, feedback costs and sleeping receivers. For scale, the first three offered rates equal the nominal reading count in one cell. A real v1 upload can contain multiple readings or messages and may use a different PHY.

| SF | Attempts/h | Pure ALOHA | Slotted ALOHA | Reserved with grant | Attempts/h where reserved overtakes pure |
|---|---:|---:|---:|---:|---:|
| 5 | 1,920 | 89.22% | 88.18% | 85.50% | 11,249 |
| 7 | 960 | 88.83% | 88.70% | 85.50% | 3,747 |
| 9 | 480 | 87.95% | 88.62% | 85.50% | 1,070 |
| 9 | 2,400 | 80.22% | 83.29% | 85.50% | 1,070 |

Short packets can pay more for guards than they save in collisions. At SF9, reducing missed permission from 5% to 1% shifts the crossover from 1,070 to 210 attempts/h. These are mathematical examples, not supported tower capacities. In real LoRa systems, interferer power, other spreading factors and reverse traffic matter. [Van den Abeele et al.](https://arxiv.org/abs/1705.05899) found downstream transmissions reduced confirmed uplink delivery in their multigateway LoRaWAN simulation. A real comparison should separately count receiver decode and sender confirmation, including the time and energy spent learning the outcome.

## Separate experiment with one retained assignment

Would one extra lease help a busy venue? Outside v1, the [crowd experiment](../tools/qk_crowd_review.py) assigned one repeatable SR position to the most recent eligible sender whenever the live lease map would have been empty. The selection uses only prior decoded activity. It keeps the normal three windows and four-beat demand expiry. In v1, having any live assignment also enables a rapid second copy for active SR private traffic across the site. The third variant prevents the added lease from triggering that site-wide rule.

| Busy SR, 166,658 offers each | Shared attempts colliding | Downlinks occupied | Private by 10 s | By 60 s | By expiry |
|---|---:|---:|---:|---:|---:|
| Frozen v1 | 43.88% | 78.53% | 43.22% | 86.12% | 99.75% |
| One retained lease with existing copy rules | 48.14% | 99.09% | 42.28% | 80.07% | 99.40% |
| One retained lease without triggering extra rapid copies | 50.96% | 78.88% | 39.40% | 82.54% | 99.74% |

**Keep the v1 crowd policy as the control.** Each intervention reduced the number received by 60 seconds in all eight busy seeds and all eight resident seeds. Separating the copy rule recovered downlink space but still cost other contenders an open position in every wave. A high collision count alone is insufficient reason to reserve more slots. In a future test, spread fresh contenders over available windows as demand rises and hold the copy policy fixed. Include queue age, weak receivers and complete exchanges in the score.

The [access ledger](qk-access-review.csv) covers full four-hour runs. The [crowd comparison](qk-crowd-review.csv) scores original SR private offers and downlink use over the middle two hours. Its uplink attempt counts and sensor and regional reception cover the full runs. The eight populations and message generation match the [v1 workloads](qk-cell-v1.md). Changing access order can change random loss draws. The observer matched the recorded v1 role results in all 24 monitored runs. The two interventions add 32 outside-baseline runs. No radio or firmware was operated.

## Reproduction

Run from the repository root. The [observer](../tools/qk_access_review.py) uses the existing transmit ledgers and checks decoded attempts against the original collision and loss counters. Network listener-hour totals repeat across roles. Count them once per workload.

```sh
shasum -a 256 -c docs/qk-cell-v1.sha256
python3 -B tools/qk_access_review.py --layout
python3 -B tools/qk_access_review.py --contention
python3 -B tools/qk_access_review.py --contention --grant-loss .01
python3 -B tools/qk_access_review.py --work resident busy few --seeds 1710 1711 83171 83172 1953 2492 3781 9440
python3 -B tools/qk_crowd_review.py
python3 -B -m unittest discover -s tools -p 'test_qk_access_review.py'
```
