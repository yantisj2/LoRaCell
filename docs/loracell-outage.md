# LoRaCell 2G (TDMA) · Receipts for weak clients during a backbone outage

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

Use the **spare access slot** at busy towns and hubs. Add **home rescue**
where a client can recover valid timing from an existing signed rescue map.
At 8,439 planned direct messages per hour, the combined policy recovered
315 additional confirmations across 32 runs. The share of missing receipts
fell by 57%. The 99% result is a pooled eventual rate. Eight of the 32
runs still missed that threshold.

[Totals](loracell-outage.csv) · [Individual trials](loracell-outage-seeds.csv)
· [Simulator](../tools/loracell_outage.py) · [Controller and memory budget](loracell-r2.md)
· [Local explorer](../sites/loracell/public/compare.html#controller)

## What the experiment measures

Four dual-radio hubs form a ring. Four busy towns and 16 home sites
each have one radio. Local Wi-Fi connects boards within a site. All
inter-site transfers use LoRa. The 0–3 link fails for 15 minutes.
A preauthorized detour becomes available after 60 seconds. A complete
partition, loss of PPS and simultaneous tower failures are outside this test.

The table counts all six planned DMs in each conversation **opened during
the outage** with a weak sender or recipient, across the entire region.
A missing DM can block later replies. They remain in the denominator.
Confirmation requires the recipient's proof to reach the sender by one hour
after the opener. The three-minute clock starts at each DM's creation.
The restoration column counts only proofs returned while the link was
down, even for conversations opened seconds before restoration.

| Traffic and runs | DMs/h | Original by close | Home rescue by close | Within 180 s | Before restoration | Runs ≥99% | Lowest run |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original medium | 7,002 | 98.94% | 26,051 / 26,160 (99.58%) | 94.66% | 76.06% | 28/32 | 97.41% |
| Original busy | 8,439 | 98.24% | 31,331 / 31,572 (99.24%) | 91.04% | 71.76% | 24/32 | 97.48% |
| Fresh medium | 6,961 | 99.39% | 13,252 / 13,302 (99.62%) | 94.06% | 75.39% | 13/16 | 97.98% |
| Fresh busy | 8,359 | 98.68% | 15,426 / 15,534 (99.30%) | 91.68% | 71.82% | 12/16 | 98.59% |
| Fresh overload | 11,109 | 93.68% | 19,794 / 20,868 (94.85%) | 85.32% | 63.70% | 2/16 | 86.31% |

For traffic specifically between the districts at either end of the
failed link, original busy weak receipts improved from 1,588 to 1,611
of 1,614. Fresh busy improved from 719 to 732 of 732. These are
geographic subsets. Some replies traversed a restored link.

## Which retry helped?

| Busy option | Weak receipts by close | Within 180 s | Runs ≥99% |
|---|---:|---:|---:|
| Original | 98.24% | 88.45% | 12/32 |
| Space out three receipt queries | 98.34% | 88.66% | 9/32 |
| Spare slot at hubs and towns | 99.07% | 90.85% | 25/32 |
| Let a signed map authorize this slot | 98.99% | 90.63% | 23/32 |
| Send additional signed maps | 99.03% | 90.56% | 23/32 |
| Spare slot at all sites with current grant | 98.96% | 90.70% | 25/32 |
| All sites with randomized backoff | 98.99% | 90.50% | 24/32 |
| Backoff and earlier queries | 98.86% | 90.18% | 21/32 |
| **Home rescue** | **99.24%** | **91.04%** | **24/32** |
| Home rescue, skip queries when queued | 99.14% | 91.55% | 25/32 |

The original busy runs missed 556 proofs. Of those, 300 were blocked
replies, 131 original uploads failed, 29 receipt uploads failed, seven
DM downlinks failed and 89 receipt downlinks failed. No loss in this
cohort ended on the inter-tower leg. With home rescue, 74 blocked replies,
25 DM uplinks, eight receipt uplinks, one DM in transit, six DM downlinks
and 127 receipt downlinks still missed. More messages reached recipients
and generated proofs. Returning those proofs is the next bottleneck.

Home rescue improved 26 busy runs and regressed in five. The simpler
spare slot passed one more run but its worst run reached only 94.28%.
Home rescue raised the minimum to 97.48% and used no additional tower
broadcasts. The extra-broadcast option sent 190,080 more signed maps
over 128 simulated hours. Keep that option off.

## On-air rules and memory

- Keep the entire original calendar. A private message, receipt or existing
  receipt query at the head of a client queue qualifies after 30 seconds
  with an estimated margin below 6 dB. Skip a client already marked as
  transmitting this beat. No true RF tier, remote queue state or advance
  knowledge of the cut is used for admission.
- On each participating radio, fit one 64-byte uplink with a 30 ms guard.
  A hub uses 116.992 ms of SF9 airtime in 17 of 18 beats. A busy town uses
  209.408 ms of SF10 every beat. Both end by 9.7 seconds. A home site
  listens at SF10 in the half of the four feeder turns opposite its own
  appointment. Use the sixth keyed fallback center. Preserve all scheduled
  alarm, sensor, return and backhaul turns. Simultaneous attempts collide.
- The original and spare-slot plans require a current grant. Home rescue
  also accepts a fresh signed SF10 map at home sites for this one slot
  with matching admission and context. It cannot override a forced outage.
  It assumes the same timing recovery as the modeled emergency service.
  In the original busy trials 2,084 permissions depended on recovering
  timing. Until independently verified, use the grant-only option as the
  conservative estimate. No increase in signal strength was assumed.
- The three original queries are at beats 18, 45 and 90. Spaced queries use
  beats 12, 48 and 165. Early queries use beats 8, 20 and 45. Backoff tries
  with a probability of one half per eligible opportunity. Queue first omits
  a query if clients have other work waiting. None adds a receipt, timer
  or packet pool. No acknowledgment is inferred from a relay.
- The host compiles the same [C11 controller](../tools/loracell_r2/controller.c)
  for every policy. It controls admission, expiration, packing, rerouting
  removal and Wi-Fi reservations. Python simulates access, scheduling,
  path selection, loss, custody and endpoints. The static Wi-Fi configuration
  is six RX and five TX buffers with a deliberately long 500 ms hold after
  a 3 ms transfer. Each directed queue holds 192 records. The separate
  192-record recovery table tracks pending retries per cell.
- The HTV4 R2 estimate stays at **98 KiB internal free** with 32 KiB extra
  runtime demand and **852.91 KiB of PSRAM free**. The scheduler reuses
  existing timing, queue age, link estimate and permission state. This
  assumes it fits existing code and stack allowances. The previous ESP32-S3
  link probe was 736,896 bytes. These runs do not measure a running radio's
  heap, timing or complete firmware size.

## Capacity and limits

At 8,439 DMs/h, confirmed network traffic rose from 8,387 to 8,405 DMs/h.
Ten-second reception held at 47.71% to two decimal places.
Routine readings rose from 98.39% to 98.65%, group listener reach from
99.79% to 99.87%, and priority reports from 12,282 to 12,288 of 12,288.
The busy peak with home rescue was 94/192 queue entries, and the
sampled retry table reached 111/192. Extra-slot transmissions consumed
36.27 aggregate client seconds/hour including collisions. Net airtime
grew by 9.82 client and 4.57 tower seconds/hour across all sites.

These differences vary with traffic. Fresh busy group reach moved from
99.85% to 99.83% and priority reports fell from 6,144 to 6,142. Medium
priority traffic also lost three reports on the original traces and two
on fresh traces. Weak priority reports born in the cut arrived within
three minutes in all four home-rescue cohorts. Matching the offer and
holding appointments fixed does not ensure identical packet outcomes.
Transmission order can shift random draws. Ratings describe this model,
including assumed isolation between concurrent links, without field data.

**Overload at 11,109 DMs/h** reduced weak confirmation to 94.85% and
network confirmation to 96.71% with home rescue. The link queues peaked
at 117/192. The separate recovery table filled, preventing 3,649 retry
registrations across 16 four-hour runs. Those events do not equate to
3,649 lost messages. The original plan also filled the table. Neither
plan dropped an outbound queue admission or missed a local Wi-Fi transfer.
Skipping receipt queries when busy reached 95.55% weak confirmation under
overload but reduced network confirmation to 96.55%. This variation also
lost 30 weak confirmations compared with home rescue in the original busy
runs. It remains an experiment.
Keep the existing memory caps. Around 8,400 DMs/h is a tested operating
point for this mix and topology. The sweep does not locate a precise ceiling.

## Reproduce

Use Python 3.11 with assertions enabled and a C11 compiler. Each run
includes a warm-up hour, two scored hours and a drain hour. The original
16 seeds and eight fresh seeds each run with three and four devices per
home. Fresh trials compare four policies at three loads. The reporter
matches the original 64 controls to the R2 study, checks demand hashes and
denominators across each pair, and keeps the load levels separate.

```sh
python3.11 -B tools/loracell_outage.py --workers 12 > /tmp/lc-original.csv
python3.11 -B tools/loracell_outage.py --workers 12 --levels plus ten double \
  --options base slot hybrid drain --seeds 92301 92302 92303 92304 92305 92306 92307 92308 \
  > /tmp/lc-validation.csv
python3.11 -B tools/loracell_outage_report.py /tmp/lc-original.csv /tmp/lc-validation.csv > /tmp/lc-totals.csv
cmp /tmp/lc-totals.csv docs/loracell-outage.csv
python3.11 -B -m unittest discover -s tools -p 'test_loracell_outage.py'
```

The reporter with file arguments writes the ordered trials in docs.
Without arguments it reads the saved trials and prints the totals.
Jonathan Yantis. Code and documentation under MIT. Both original
simulation datasets under CC BY 4.0.
