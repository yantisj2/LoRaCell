# LoRaCell 2G (TDMA) · Light traffic and priority alarms

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

**QK-TDMA candidate · Offline experiment**  
Jonathan Yantis · MIT · [Results and counts](loracell-spare.csv) CC BY 4.0

The first change worth testing on hardware is a bounded store of unconfirmed messages at the destination tower. In the 24-cell model the biggest benefit was shortening long waits. At a target of 1,035 private posts/h the median fell from six seconds to five, while the 99th percentile fell from 489 seconds to 110. A second change protects intermittent priority traffic during overload by giving authorized clients access to otherwise unused receipt positions.

These are experiments on the [expanded regional schedule](loracell-regional-baseline.md). [Frozen v1](qk-cell-v1.md) is unchanged. The results describe simulated delivery to devices. They do not qualify equipment, availability, spectrum use or emergency service.

## What 99.9% means

At the quiet setting, 16,373 private posts actually entered the system. **16,371 arrived and 16,363 brought a receipt back**, or 99.988% received and 99.939% confirmed. Seven additional planned replies never started because an earlier turn failed or arrived too late. Including them gives 99.945% delivered and 99.896% confirmed across 16,380 planned turns. Receipt success on submitted posts ranged from 99.845% to 100% across eight seeds. Seven seeds met 99.9% on that measure. The same devices and fades affect many messages, so the trials cannot establish a field guarantee.

Use all planned turns for conversation quality. These include the entire six-turn exchange, with a 5–90 s human pause after each successful decode. Every delay starts at the individual post's submission. A dialogue closes one hour after its opener. Missing turns count against deadlines and quantiles. A blank percentile means that fraction never arrived.

| Regional target/h | Mode | Median / p90 / p99, seconds | By 10 s | By 60 s | Delivered by close | Receipt by close |
|---:|---|---:|---:|---:|---:|---:|
| 261 | Elastic | 5 / 31 / 77 | 66.89% | 98.02% | 99.902% | 99.829% |
| 1,035 | Current | 6 / 33 / 489 | 63.79% | 96.11% | 99.096% | 98.962% |
| 1,035 | Elastic | 5 / 31 / 110 | 66.47% | 97.39% | 99.945% | 99.896% |
| 2,070 | Elastic | 6 / 31 / 113 | 65.74% | 97.05% | 99.912% | 99.872% |
| 4,140 | Current | 8 / 37 / 314 | 59.73% | 95.30% | 99.233% | 99.113% |
| 4,140 | Elastic | 7 / 35 / 145 | 61.97% | 96.23% | 99.892% | 99.823% |
| 8,280 | Current | 10 / 51 / 398 | 51.64% | 92.17% | 99.230% | 99.115% |
| 8,280 | Elastic | 10 / 51 / 250 | 51.75% | 92.38% | 99.580% | 99.481% |
| 12,852 | Current | 56 / 575 / — | 26.93% | 51.27% | 95.679% | 95.447% |
| 12,852 | Elastic | 58 / 590 / — | 26.55% | 50.62% | 95.633% | 95.403% |

At 1,035/h, 77.71% of local turns and 15.35% of inter-cell turns arrived within ten seconds. Delivered inter-cell traffic spent 12.90 s on the trunk alone on average. First messages reached 40.29% in ten seconds and replies 71.71%. By five minutes, 99.70% of planned turns had arrived and 99.49% had receipts. Initially weak recipients reached 99.77% by close. All six messages arrived in 99.93% of exchanges and all six receipts returned in 99.67%.

Keeping every device listening each beat raised the ten-second result from 67.04% to 72.30% on the first four quiet seeds. Grant checks among non-subscribers rose from 1.57 to 3.69 million over those runs. Keep 30-second standby and 90/180-second promotion for ordinary users. Consider ten-second monitoring for powered dispatch devices.

### Spending spare airtime

The [scheduler](../tools/loracell_spare.py) uses the preceding 12 beats of ordinary downlink objects. After at least three beats, enable extras at or below 45% and suspend at or above 62% of nominal SR capacity. MR and LR thresholds are 55% and 75%. Nominal capacity is 16 objects per SR beat and three elsewhere. The actual calendar still limits every send, including shorter page beats. Ordinary work goes first. Extras stop at 75% ordinary utilization in the current beat or after eight extra objects in SR and one elsewhere.

* Keep up to 64 records per tower. Protect space for unconfirmed posts as the book fills. Cancel their extra transmissions when the recipient's receipt reaches its serving tower. Keep a single identity for original and repeats. The receiver delivers once. Lost return paths never grant receipt credit.
* Try the next eligible position on another center, then use offsets of 3, 7, 13, 21, 34, 52, 75, 105, 140, 180, 225, 275 and 325 beats from first transmission. Suspend through pressure and expire by 336 beats or object expiry. Receipt copies have no acknowledgment of their own. They normally get two extra opportunities, with up to eight on marginal links if room permits. This is a trial schedule. Long retention, duplicate suppression and the cost of late pages need hardware checks.
* The CSV includes immediate echoes, delayed repairs, both with a short-lived congestion gate, a 48-entry adaptive version and the 64-entry elastic version. The first three use three seeds. Compare them against matching seeds only. The current reference is the 36-radio weighted expanded layout without these extras.

At 1,035/h downlinks cost 1,349 versus 1,103 transmitter seconds per network hour. Peak site TX rose from 380 to 392 seconds in the rolling hour plus one beat. Periodic readings collected were 98.59% versus 98.60%, with multicast listener delivery at 99.34% versus 99.36%. These totals include concurrent transmissions, with guards enforced in the calendar. They exclude carrier transmission, receive time and Wi-Fi.

At 12,852/h the SR gate was open only 1.84% of the time. Some MR and LR cells still had room. The ten-second share declined 0.38 percentage points and eventual receipt share declined 0.04 points. In the four-seed surge, the middle scored hour admitted all busy openers and the surrounding periods retained an independent 8%. SR extras were enabled for 100%, 6.7% and 54.1% of beats in the preceding half hour, surge hour and following half hour. Conversations outlive the surge. The trailing half hour still had queued work. The controller uses local demand and does not assume the whole network empties at once.

## When priority traffic fires

Two previously admitted clients per cell can originate marked events. They keep sending ordinary traffic at the usual priority. The experiment adds eight simultaneous regional incidents per hour. Each incident adds one alarm and one independent private message per cell within three seconds. The clients alternate roles. Half the messages stay local and half cross cells, all between priority clients. There is no direct client path.

The 384 additional originals/h account for about 0.97% of the overloaded region's original workload. A second test at 30 incidents/h adds 1,440 originals/h, about 3.53%. These percentages use planned ordinary private turns, periodic readings, group publications and events. They exclude copies, return traffic and forwarding. The 5% goal applies to original traffic in the region. A synchronized burst, a single cell or the priority airtime fraction can exceed it. The simulator constrains the input and assumes honest credentials. An implementation needs authenticated class authorization, a per-client burst limit and a per-cell budget. Excess traffic should fall back to ordinary service.

An alarm expires 180 seconds from its occurrence and counts only at the district collector. It has hop custody and no application receipt. An urgent private message has one hour from submission and requires a receipt back at its source for confirmation. The six-turn ordinary conversations stay separate. The [priority model](../tools/loracell_priority.py) compares these rules.

1. **Ordinary service** (`fifo`) injects exactly the same events without special treatment. **Queue priority** (`queue`) moves pending events and their receipts ahead of ordinary sender work at beat boundaries. It expedites first downlinks and up to one priority record per new trunk parcel. Existing custody retries come first. Up to eight expedited records share the 256-record link limit.
2. **Protected access** keeps every return position associated with a transmitted private post reserved, including when its receiver was silent. The tower advertises vacancies in the last four return positions, or three in MR/LR. Up to two authorized clients rotate through them. A fresh valid grant and timing are required for TX. A byte in compact grants carries the vacancy mask and prior results. The model assumes space in the periodic full schedule. A special attempt uses one existing position per client per beat. No permanent sensor or ordinary receipt slot is taken.
3. **Full-size service** (`full`) uses only events pending at the grant. A failed special attempt re-enters the ordinary queue on the next beat. The two priority clients monitor every beat. Both alarm and message special uploads are charged at 64 bytes. The [envelope check](../tools/test_qk_envelope.mjs) fits a 16-byte nested payload in 64 bytes. In SR / MR / LR a reallocated position uses SF7 / SF8 / SF9 with 30 ms guards, inside the existing 82.352 / 122.416 / 202.544 ms return positions. The grant selects the special profile. Actual receipts retain SF8 / SF9 / SF10. Standard access remains available for fallback.
4. Priority copies can use eight additional cache entries above the ordinary 64. Up to one extra priority copy per site per beat can bypass the busy gate. Data copies stop on local receipt custody. Full service permits seven blind receipt copies. The `economy` experiment limits these to one for good links and three for marginal links. All other rules stay the same.

The short-object sensitivity runs assume a 48-byte special upload. `protect` lends one position with ordinary standby. `watch` adds ten-second priority monitoring. `paired` permits two simultaneous grants. Those three allow same-beat FIFO decisions and are optimistic. `strict` freezes the special upload at grant time. These rows test scheduling only. A general nested private payload cannot be credited with the 48-byte result.

The `placed-` prefix changes which devices hold the two priority roles. If a proposed device has less than 6 dB estimated two-way margin, choose another already enrolled device in that cell with at least that margin. This changed 82 of 384 role assignments across eight seeds. Transmit powers, obstructions and fading are unchanged. Compare against `placed-fifo` for the same sites. For a fixed sensor in a poor location, this experiment is a reason to test better coverage or a different receiver before promising critical service. It does not repair that sensor by changing its label.

### Overloaded region

At 12,852 ordinary planned messages/h, 25,920 periodic readings/h and roughly 330 group publications/h, eight seeds supplied 3,072 alarms and 3,072 urgent messages in each comparison. Backhaul loss was 5% per transmission. Event traffic is additional. The first three rows use identical device assignments. The last two use the same screened group as one another.

| Service | Alarm by 60 s | Alarm by 180 s | Urgent by 10 s | Urgent by 60 s | Urgent received | Receipt by 60 s | Receipt by expiry |
|---|---:|---:|---:|---:|---:|---:|---:|
| Ordinary | 58.98% | 86.04% | 5.86% | 47.59% | 98.60% | 27.93% | 97.92% |
| Queue priority | 63.18% | 91.44% | 7.45% | 49.15% | 98.70% | 28.81% | 97.85% |
| Full-size | 94.92% | 97.30% | 21.55% | 91.02% | 99.25% | 65.76% | 99.09% |
| Screened, ordinary | 61.56% | 91.41% | 7.52% | 52.38% | 99.97% | 32.00% | 99.93% |
| Screened, full-size | 99.45% | 100% | 23.54% | 96.58% | 100% | 72.75% | 100% |

**The access link is the main limit.** Full-size service delivered 2,989 alarms. Of the 83 misses, 81 never reached the first tower. All 83 were from the 704 alarms generated by initially weak senders. Of 3,072 urgent messages, 3,049 arrived and 3,044 were confirmed. On busy SR origins alone, alarm delivery by 60 s went from 48.44% to 99.09% and urgent delivery from 39.32% to 95.18%. Across all cells 38.02% of local urgent messages and 5.08% of inter-cell urgent messages arrived in ten seconds. A priority label cannot eliminate the wait for a trunk turn.

Ordinary planned receipt completion went from 95.37% to 95.35%, periodic collection from 97.34% to 97.42% and multicast listener delivery from 99.04% to 99.12%. Network downlink TX increased from 3,554 to 3,652 seconds/h. Small differences can be sampling noise. In four quiet seeds, full-size service moved one-minute urgent delivery from 81.58% to 91.02%. At 8,280/h the same comparison went from 66.54% to 89.97%.

With 15% independent trunk erasures in four busy seeds, full-size one-minute alarm and message delivery reached 91.47% and 83.14%, respectively. Urgent confirmations reached 97.79% by expiry. Even the screened group saw only 90.04% one-minute message delivery. With 30 incidents/h at 5% loss, the screened group lost one of 5,760 alarms before the 180-second deadline. Zero losses on the smaller test cannot establish 99.9% service.

### Which retry policy to use

Start with full-size protection for occasional events. If bursts persist, reduce the blind copies of priority receipts first. The service change can be local to the destination tower. The runs below compare fixed settings. A live switch between these two priority policies still needs testing.

| Incidents/h | Priority service | Alarm by 60 s | Urgent by 60 s | Urgent confirmed | Ordinary planned confirmed | Extra priority copies in run |
|---:|---|---:|---:|---:|---:|---:|
| 8 | Full-size | 94.92% | 91.02% | 99.09% | 95.35% | 46,475 |
| 8 | Economy | 94.95% | 91.05% | 98.73% | 95.43% | 14,283 |
| 30 | Full-size | 93.56% | 87.71% | 96.60% | 92.77% | 83,956 |
| 30 | Economy | 93.30% | 88.80% | 96.49% | 94.88% | 27,044 |

Compare copy counts within each pair. The first pair spans 32 regional hours and the second 16, including warmup and follow-up. A copy is an object transmission and two objects can share an SR packet. At 30 incidents/h the shorter policy reduced total network downlink TX by 262 s/h. The 0.10-point difference in urgent confirmation is small relative to seed variation. Keep the protected upload and routing priority even if the receipt budget shrinks.

## Reproduce and interpret

The [results](loracell-spare.csv) cover 84 scenarios and 442 four-hour simulations, totaling 1,768 regional hours with 884 hours of scored cohorts. The same seed reproduces the ordinary offers, topology and baseline RF population for each paired comparison. Retries, replies and subsequent random packet outcomes can diverge. The surge and extra loss tests use the first four seeds. The CSV lists the exact seeds and denominators. Use a new cache when the code, inputs or dependencies change.

Run from the repository root with Python 3.

```sh
runs=$(mktemp -d)
python3 -B tools/loracell_spare.py --study --workers 6 --cache "$runs" > /tmp/loracell-spare.csv
python3 -B tools/loracell_spare.py --study --cache "$runs" --per-seed > /tmp/loracell-seeds.csv
python3 -B tools/loracell_spare.py --work quiet --mode elastic --seeds 1710
python3 -B tools/loracell_spare.py --work busy --service full --episodes 8 --loss 5 --seeds 1710
python3 -B tools/loracell_spare.py --work busy --service economy --episodes 30 --seeds 1710
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
shasum -a 256 -c docs/qk-cell-v1.sha256
```

* `all_*` covers ordinary planned conversations. `*_submitted_pct` uses posts generated before close. `alarm_*` and `urgent_*` count the additional events. `hot_*` restricts those events to SR origins, `edge_*` to initially weak senders. `fresh` and `landed` cover periodic samples only. The alarm TTL starts at generation. Normal periodic readings retain the regional study's forwarding lifetime from tower acceptance.
* The 24 independently PPS-backed cells serve 1,296 clients with 36 radios. Only co-located boards use local Wi-Fi. The scenario retains LoRa feeder stars, a LoRa triangle, encrypted object sizes, frequency changes and a full schedule each minute. Each weak client misses six consecutive grants per half hour. The simulator charges calculated LoRa airtime for each event transmission in the existing calendar. Hardware timing and complete wire formats remain unverified.
* The inherited model assumes valid authentication and successful custody state reconciliation, including when the next grant is missed. Full-schedule packing, memory bounds on devices, missed confirmation ambiguity, co-site blocking, inter-cell interference, mobility and simultaneous infrastructure failures still need validation. The emergency tests use fixed clients and working routes. The available margin and the synthetic RF population drive results more strongly than small differences between retry policies.
