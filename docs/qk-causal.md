# How much chat fits in one QK cell?

Offline simulation, 29 December 2026 · Jonathan Yantis · MIT · Derived CSV data CC BY 4.0

**Keep the [v1 comparison baseline](qk-cell-v1.md) frozen. Test a client-only change to how unleased senders choose an SR window and a spreading factor.** Its largest benefit was getting more replies through promptly in a busy venue. It had little effect on eventual completion. The [QK results](qk-causal.csv) and [channel comparison](qk-chat-channel.csv) are simulations. Neither qualifies a radio, a timing profile or sender-verified receipts.

## Mixed traffic with real reply dependencies

Each conversation starts with one post. After the recipient first decodes it, that person waits a sampled 5, 10, 15, 20, 30, 45, 60 or 90 seconds before replying. Repeat up to six alternating posts. Retransmissions cannot create extra replies. A missing post stalls the rest. All six planned turns stay in the denominator. Use each post's own submission time for the 10 s and 60 s tests. Completion requires all six first decodes within one hour of the opener, including think time. The original [v1 results](qk-cell-v1.csv) generated replies even after loss. The v1 column below reruns its scheduler with the same new workload as the candidate.

| Local SR workload | Conversations per policy | Posts within 10 s, v1 → candidate | All six individually within 60 s | All six within the hour |
|---|---:|---:|---:|---:|
| Resident, 1,152 planned posts/site-hour | 16,565 | 59.84 → 61.97% | 79.61 → 81.84% | 99.23 → 99.24% |
| Busy, 1,728 | 24,954 | 48.45 → 52.94% | 52.72 → 61.02% | 99.15 → 99.15% |
| Visitors, 1,344 | 9,730 | 55.63 → 58.86% | 71.36 → 75.47% | 98.68 → 98.78% |
| Four SR speakers, 1,152 | 8,259 | 85.57 → 85.50% | 87.09 → 87.31% | 98.91 → 98.97% |

Busy shared SR uplink collisions fell from 44.45% to 40.69%. Only 2.49% of busy local exchanges met **all six** 10-second deadlines, up from 1.74%. Across different sites, all six one-minute successes rose from 37.38% to 40.86% in the busy mix and slipped from 57.79% to 57.66% in the resident mix. Intersite completion moved from 97.63% to 97.48% and 97.73% to 97.55% respectively. A local contention change has limited influence on intersite delivery.

The first four seeds screened multiple rules. In each of the eight paired populations both local deadline metrics improved for resident and busy loads. In the second four, mean busy gains were 4.13 and 7.97 percentage points respectively. These are descriptive comparisons with shared users and correlated events. The four-speaker and visitor checks used four seeds each. A shared seed fixes the population and planned exchanges. The two policies can take different sequences of radio draws.

### What the candidate changes

In [the experimental scheduler](../tools/qk_causal.py), `tilt` applies only to open SR contention in a beat with no leases assigned. Keep v1 when there is any assignment. A grant, timing and backoff eligibility are still required. Keep all three windows, guards, sensor positions, packet sizes, retries, sleep schedule and hop rules.

1. Estimate load using the current grant's visible history of private downlink counts, up to four beats. Below three per beat, use the first ready opportunity and randomize first-window retries as in v1.
2. Under load, pick uniformly among remaining windows that could fit the head message's 10 s deadline. Allow 0.9 s from window start for the uplink block and local downlink opportunity. This is a heuristic. Scheduling, listening and RF still determine delivery. Spread overdue traffic and feedback without a ready message across remaining windows. Choose once per beat.
3. A sender with under 6 dB estimated margin or two failures stays on SF8. Otherwise, choose an SF7 position directly with probability 0.4, and pick from all open positions the rest of the time. Three of six are SF7, so the overall strong-client probability rises from 50% to 70%. No client gets extra link gain or an additional attempt.

| Busy SR rule, eight seeds | Within 10 s | All six individually within 60 s |
|---|---:|---:|
| v1 | 48.45% | 52.72% |
| Spread uniformly | 44.46% | 51.37% |
| Deadline only | 51.72% | 54.28% |
| SF preference only | 49.52% | 59.87% |
| Combine both | 52.94% | 61.02% |

Deadline filtering accounts for most of the improvement at 10 s. The SF preference alone accounts for most of the improvement over six turns. No extra grant field or per-peer table is needed. The CSV also includes load-only spreading (`adaptive`), immediate handling of newly ready traffic between windows (`balanced`) and other probabilities and deferrals. The [source](../tools/qk_causal.py) specifies each rule.

### Sensor and group checks

Every resident or busy run offers 1,296 × 20 = 25,920 readings per hour. The 24 sites keep v1 mixed routing, live groups, weather, IP, two-radio BLE extensions, paging and 90/180 s activity. The weak population misses six consecutive grants every 30 minutes, or twelve in the visitor check. There is no added link budget.

| Service over eight four-hour runs | Resident, v1 → candidate | Busy, v1 → candidate |
|---|---:|---:|
| Core readings of 829,440 offered | 814,717 → 814,853 | 814,115 → 814,310 |
| Received before next sample | 81.423 → 81.404% | 80.698 → 80.879% |
| Weak readings before next sample | 72.865 → 72.879% | 71.751 → 72.133% |
| Regional group listener receptions | 99.287 → 99.341% | 99.228 → 99.314% |
| Mean SR site TX seconds/h | 226.64 → 227.04 | 271.22 → 271.60 |

No sensor capacity was reallocated. Small regressions occurred in individual runs. The largest paired core-delivery decline was 0.068 percentage points across the two workloads. The largest weak freshness decline was 0.497 points. These runs do not establish strict non-inferiority. QK also inherits [the v1 modeling limits](qk-independent-review.md), including idealized resolution of some uplink outcomes.

## Messaging only

Switch off samples, weather, group posts and intersite private traffic. Preserve the same towers, guards, control, admissions and fixed slot geometry. Each SR serves 96 peers in one local domain. All sites run independently with local traffic. MR and LR rates are given in the CSV for reproducibility. Do not add their traffic to a single SR tower or compare a 24-site sum with one repeater. The main comparison keeps the 10-second receiver cycle active for all QK peers (`awake`). It retains missed grants and RF impairments. The `standby` sensitivity run restores 30-second paging and 90/180-second activity.

| Planned/SR-hour | Candidate delivered/h | Within 10 s | Within 60 s | All six individually within 60 s | All six within hour |
|---:|---:|---:|---:|---:|---:|
| 450 | 444 | 76.4% | 98.1% | 92.2% | 99.22% |
| 600 | 597 | 73.7% | 98.1% | 92.4% | 99.15% |
| 750 | 745 | 71.9% | 97.9% | 90.9% | 99.31% |
| 900 | 896 | 70.2% | 97.6% | 89.0% | 99.33% |
| 1,200 | 1,194 | 66.1% | 96.4% | 83.7% | 99.17% |
| 1,350 | 1,345 | 63.6% | 95.7% | 79.5% | 99.24% |
| 1,500 | 1,500 | 61.2% | 94.6% | 74.6% | 99.24% |
| 1,650 | 1,657 | 58.1% | 92.9% | 67.4% | 99.28% |
| 1,800 | 1,806 | 55.0% | 91.1% | 60.2% | 99.25% |
| 1,950 | 1,955 | 52.1% | 88.9% | 53.1% | 99.28% |
| 2,100 | 2,098 | 48.3% | 85.5% | 43.4% | 99.08% |
| 2,400 | 2,396 | 39.9% | 75.9% | 23.4% | 99.19% |
| 2,700 | 2,678 | 29.9% | 59.6% | 7.2% | 98.78% |
| 3,000 | 2,892 | 21.6% | 44.2% | 2.0% | 96.10% |

For a venue that values an uninterrupted exchange, 750/h is the highest sampled load with at least 90% of all conversations meeting every one-minute deadline. For a 95% per-post target, the highest passing rate is 1,350/h. At 1,800/h the candidate filled only 69.2% of scheduled downlink positions, yet almost 40% of conversations missed a one-minute deadline. The first source overflow in this grid occurred at 2,700. At 3,000, the candidate dropped 84 private submissions from full source queues over the scored hours, versus 473 for v1.

With 30 s standby at 1,800/h, 49.87% arrived in 10 s and 90.12% in 60 s. Staying active every beat on the same four seeds raised these to 54.77% and 90.59%. Both completed 99.26% of conversations. At 3,000/h standby completed only 72.12% versus 95.56% with every beat active. The faster apparent 10 s result in that overloaded standby run coincided with fewer delivered messages and more stalled conversations.

### What the MeshCore comparison can support

[The channel simulator](../tools/qk_chat_channel.py) is an independent traffic model. No MeshCore design is added to QK. The reference [chat implementation](https://github.com/meshcore-dev/MeshCore/blob/main/src/helpers/BaseChatMesh.cpp) supports learned routes and a returning ACK. The [packet format](https://github.com/meshcore-dev/MeshCore/blob/main/docs/packet_format.md) permits one-, two- or three-byte path hashes. [Repeater controls](https://github.com/meshcore-dev/MeshCore/blob/main/docs/cli_commands.md) include forwarding delays and channel activity detection. Neither the model's sensing probabilities nor its retry policy are claims about a firmware default.

* Use the same distribution of six-turn exchanges among 96 listening peers. Each run is four hours with uniform conversation starts. Measure openers in hours two and three and allow an hour of follow-up. Traffic generation uses the same gap choices and seeds, with independent populations across architectures. A direct path takes one forward and one reverse transmission. A learned one-repeater path takes two in each direction. Charge a three-byte path entry on the initial leg in each direction. Stop on a failed leg. Duplicate deliveries get an ACK and cannot generate a second reply.
* [Aspen's RF load study](https://ve6slp.ca/projects/meshcore/load/) gives 53.38 ms for a 38-byte request and 30.34 ms for a 6-byte ACK at SF7, 250 kHz, CR 4/5, preamble 32, explicit header and CRC. The model reproduces those durations and scales symbol time for [a common US 62.5 kHz profile](https://meshcorelearning.org/your-first-meshcore-configuration/) and a hypothetical 500 kHz control. Also test a 54-byte request. The QK [envelope fixture](../tools/test_qk_envelope.mjs) fits a 16-byte body into 64 bytes with nested protection. The comparison is for short single-packet posts, with different envelopes and reverse traffic. It gives no throughput estimate for long texts or attachments.
* Model one collision domain. An overlap destroys every affected packet, without capture. A busy sender serializes its own transmissions. A different sender detects existing channel activity with the specified probability per check and, if detected, waits until clear plus 5–100 ms. Zero detection is the unslotted ALOHA case. The [classical ALOHA analysis](https://www.mdpi.com/1424-8220/19/4/838) applies to isolated packet attempts. Here each successful hop and ACK consumes another opportunity. Do not apply the single-packet peak directly to user messages.
* An uncontested leg independently succeeds 98% of the time in the main comparison. Wait 100–300 ms to forward and 200 ms to start an ACK. If no ACK returns, retry from the origin after a random 4–10 s up to three total starts. The sensitivity grid includes 95% clear-leg success and five starts. These are assumptions. No discovery, redundant floods, stale route, administrative or background traffic, hidden-node geometry, regional duty limit, per-firmware queue limit or external interference is applied. Sensing costs no extra airtime. ACK return and first decode have separate counters. QK pays for scheduled control and repair but has no optional end-to-end receipt in this workload.
* For an access comparison, the `cell` channel control sends 64-byte frames at SF7 then SF8 and 32-byte responses at SF7 then SF8, BW500 with QK airtimes. It has one relay and no tower schedule, listening gaps, batching or correlated weak-client fades. Even this control differs from QK in repair and link conditions. The fast and narrow profiles do not have identical coverage. Holding clear-leg probability constant isolates packet duration, without crediting a narrower channel any sensitivity advantage.

### Capacity and reliability at the same demand

Use a planning threshold of 90% of planned posts arriving within 60 s, including lost or never submitted replies. The first numeric column is the highest sampled **planned** posts per hour that passed. It is an illustrative service target. The other columns use the same 1,800 planned posts/h in every row. Ranges pair 50% and 80% busy detection for a free-running channel. They are scenario results, not confidence intervals. Each row uses eight seeds. All rates count one destination decode per message.

| One local domain | Highest passing plan/h | Within 10 s at 1,800/h | Within 60 s | Six complete within hour |
|---|---:|---:|---:|---:|
| v1 scheduler, awake | 1,650 | 49.9% | 88.5% | 99.30% |
| Candidate, awake | 1,800 | 55.0% | 91.1% | 99.25% |
| MeshCore-like 62.5 kHz, one repeater | 525–1,200 | 47.9–70.6% | 57.7–80.4% | 37.4–68.2% |
| MeshCore-like 62.5 kHz, direct | 1,950–3,600 | 87.0–97.0% | 92.6–99.0% | 87.6–98.2% |
| MeshCore-like 250 kHz, one repeater | 2,700–5,400 | 92.4–97.9% | 96.4–99.6% | 93.8–99.2% |
| 500 kHz short frames, one repeater | 4,800–9,000 | 97.7–99.0% | 99.4–99.9% | 98.9–99.8% |
| ALOHA, 62.5 kHz, one repeater | 300 | 34.4% | 42.5% | 19.8% |
| ALOHA, 500 kHz QK-sized frames, one repeater | 1,800 | 85.4% | 91.3% | 85.5% |

At the sampled planning threshold, the candidate carries 1.5–3.4 times the planned load of the 62.5 kHz repeater model. At 50% detection the last pass was 525 and first miss 600. At 80% detection the bracket was 1,200 to 1,350. The candidate's corresponding bracket was 1,800 to 1,950. At the last passing points, actual unique delivery was 473–1,085/h for that repeater and 1,806/h for QK. The candidate ties the 500 kHz QK-sized ALOHA control on sampled load. It trails the wider short-frame and direct configurations. There is no general tenfold advantage.

* With five total tries the 62.5 kHz repeater reaches 825–1,500 planned/h at the same threshold. At 50% detection, increasing attempts from three to five at 1,800/h pushes more retries onto an overloaded channel. Its 10 s result drops from 47.9% to 37.4% while 60 s improves from 57.7% to 58.3%.
* At three attempts a 54-byte frame reduces the narrow repeater result to 450–1,050/h. At 50% detection, reducing clear-leg success from 98% to 95% takes the 38-byte result from 525 to 450/h. The 250 kHz case falls from 2,700 to 2,100/h.
* Timely conversation is a different target. At 900/h, the candidate completes 99.33% of six-turn conversations but meets every one-minute deadline in 89.04%. The narrow repeater model completes 69.4–91.1% at the same load. A radio that fails early can look fast to the subset of conversations that survive. The shared planned denominator avoids that bias.
* Requiring proof of delivery would change the comparison. At 1,800/h the 62.5 kHz repeater model delivers 57.7–80.4% of planned posts, while an ACK gets back for 43.9–69.4%. The QK result is receiver delivery only. A matched hardware test needs separate submission, decode and ACK logs with identical text, coverage, route length and receiver availability.

## Reproduce

Use Python 3 from the repository root. The runs here used Python 3.9.6. Worker processes are independent. Lower the count to reduce memory use. The study replays 636 four-hour QK scenarios and 2,151 channel settings with eight seeds per setting.

```sh
shasum -a 256 -c docs/qk-cell-v1.sha256
out=$(mktemp -d)
python3 -B tools/qk_causal.py --study --save "$out/runs" --workers 6 > "$out/qk.csv"
python3 -B tools/qk_chat_channel.py --study --workers 6 > "$out/channel.csv"
tr -d '\r' < "$out/qk.csv" | cmp - docs/qk-causal.csv
cmp "$out/channel.csv" docs/qk-chat-channel.csv
python3 -B tools/qk_causal.py --read "$out/runs" --per-seed > "$out/paired.csv"
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
```

For short experiments omit `--study` and choose a subset.

```sh
python3 -B tools/qk_causal.py --work busy --policies v1 uniform class deadline tilt --seeds 1710
python3 -B tools/qk_causal.py --work awake standby --sr-rates 900 1800 --workers 4
python3 -B tools/qk_chat_channel.py --profiles 62.5/38 250/38 --legs 2 --rates 900 1800 --tries 3 5
```

In the QK CSV, `local_*` counts same-SR conversations opened in the middle two hours. `cross_*` counts all intersite conversations and `region_*` pools every private conversation. `SR_*` also includes outbound intersite traffic, with per-post offers scored by submission time and service by actual decode time. A service count can include conversations started earlier and vary around the nominal target. Sensor, group and collision counters cover the full four hours. Blank sensor percentages mean no samples. In the channel CSV, `legs` counts one-way transmissions, `sense` controls busy detection, `clear` controls isolated leg success, and `tries` includes the first attempt. Air seconds sum all transmissions, including overlaps. Served posts are counted by delivery time. The planned cohort uses conversation start time.
