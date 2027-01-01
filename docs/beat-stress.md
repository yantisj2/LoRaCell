# Service intervals, recovery and optional ATAK

These offline experiments extend [five-second service](five-second/README.md) and the two-radio C recovery study at ad38a29. They leave the pilot configuration and on-air protocol unchanged. The authorization frame stays at ten seconds. Shorter intervals describe specific scheduled service opportunities. They do not accelerate every handset wake-up, change the offered traffic, shorten expiry or imply an end-to-end deadline.

Run from the repository root with Python 3.11, assertions enabled and the [native build prerequisites](five-second/README.md).

```sh
make compare
make simulate
make check
make smoke
WORKERS=6 sh tools/loracell_beat_replay.sh
WORKERS=6 sh tools/loracell_overlap_replay.sh
```

Each script prints a new directory under `artifacts/local/`. Keep its builds and raw results local. The reporters check every expected file before producing tables. The fixed study uses the existing default-five harness internally. Its raw `profile` field selects the parent implementation. Use the study directory, measured slot count and the reporter's `beat_s` field to identify the actual schedule.

## Fixed network

The [fixed methods and gates](five-second/service-methods.md) apply throughout. Sites 0–3 have two radios each. Towns 4–7 and outer sites 8–23 have one each. Use a ring, star or line between hubs. Each four-hour run scores plans from the middle two hours. The primary matrix uses seeds 61305, 61319, 61330 and 61342 for each graph. Light, event and busy have 416 residents. Sensors and municipal use 1,248 residents with light and busy demand respectively. Each offers 20 sensor readings per resident per hour, 384 scored alarms and 384 urgent messages. An additional ring panel uses the simulator's double demand with 416 residents, above the busy level. The name double is relative to the simulator reference load.

| Policy | Service | Purpose |
|---|---:|---|
| stock | 10 s | Mainline range4 layout with stable tie ordering for equal repair serials |
| ten | 10 s | New calendar with alternate outer passes unused, ordinary retry settings |
| five | 5 s | Proposed pilot calendar with earlier alarm retry |
| quarter | 2.5 s | Four outer passes and pilot retry settings |
| fast5, fast25 | 5 or 2.5 s | Proportional retries, including probes and reopened deliveries |
| guard5, guard25 | 5 or 2.5 s | Early custody retries using an otherwise idle turn, pilot end-to-end timers |

Each shorter schedule has paired ATAK-off and ATAK-on runs. Ten-second controls have ordinary traffic only. The primary matrix has ten arms across 60 workloads. The ring panel has all ten arms on double demand and repeats six ordinary arms on light and municipal to measure group delay and retry counts. Four guarded arms run on all three ring loads. This gives 600 + 40 + 48 + 48 observations, plus six suppressed-receipt controls on busy ring 61305. Repeat observations of the same cases are cross-checks. Never pool them as new samples.

The [quarter calendar](../tools/loracell_quarter.py) gives each outer site four 216-byte SF7 turns per direction at 2.5 s spacing. Each pair of sites shares a hub board. Within each pass the two uplink slots start at 1.550 s and 1.682976 s, and the two downlinks at 1.900 s and 2.032976 s, relative to the pass. Each slot includes 30 ms of guard. All 18 frame shapes keep the three access waves, downlink positions, sensor, return and map appointments, three two-way town exchanges and 18 SF9 backbone turns. Their placement changes. After control, a single outer radio has as little as 8.152 s before the closing guard. The shared outer schedule needs 2.128 s for four pairs of two-lane exchanges. Even the shortest original local appointment list needs 6.860 s. This implementation reduces the three staggered alarm fallback slots per side to one, freeing 0.958 s. Other layouts may trade different resources. Compare the whole calendar when evaluating the default.

| Online timer | Pilot | fast5 | fast25 |
|---|---:|---:|---:|
| Regular custody, including DMs and receipts | 20 s | 10 s | 5 s |
| Early group custody | 10 s | 5 s | 2.5 s |
| Alarm eligibility | 5 s | 5 s | 2.5 s |
| Delayed regional copy, from frame start | 90 s | 45 s | 22.5 s |
| Reopen downlink, in ten-second frames | 12, 36, 90, 180 | 6, 18, 45, 90 | 3, 9, 23, 45 |
| Ask for missing receipt, in ten-second frames | 18, 45, 90 | 9, 23, 45 | 5, 12, 23 |
| Native ATAK retry eligibility | 10 s | 5 s | 2.5 s |

Frame-based offsets round upward. Receipt probes count from the original birth frame. Eligibility still needs a real slot and staging time. Full proportional scaling also advances sensor-only custody. Guarded service preserves the original ordering, clocks and normal age-based retries. Only after ordinary selection returns empty may an outstanding non-sensor parcel repeat after two service turns, or a group parcel after one. Native ATAK retries use the service interval in both fast and guarded cases. The [build script](../tools/loracell_beat_build.sh) changes only the poll retry delay in a disposable copy of the native companion. Limits stay at eight message and four point attempts. The five-second suffix echo, human response time, heartbeat, collection and plan clocks remain fixed.

Optional service uses 12 native field companions in two crews of six at sites 8 and 12 and one native desk on hub 0. After 30 minutes, admission checks spare records per minute after ordinary service. Below 12 in any direction decline admission. If both uplinks reach 32 send all tracks to dispatch, otherwise only the two leaders. Active crews offer 5,760 positions, 264 addressed turns and 12 points with six recipients each. The 2.5 s schedule uses the opposite lane on each team site for four fixes, four mail slots and four broadcasts per ten seconds. The quarter and fast25 arms alternate two fixes with two mail slots. Guard25 interleaves one fix and one mail slot in each pass. Fix generation remains every 15 s per person. Admission and mail spacing can change with the calendar. The comparisons are between operating policies. The simultaneous differences prevent attributing all gains to one timer.

Ordinary planned turns include blocked replies. Count only receipts back at the sender, by 60 s from readiness and before one hour from the conversation opener. Score alarms at 180 s, readings strictly under 180 s and first regional listener arrival at 60 s. ATAK uses a 60 s early deadline and 180 s expiry. Histograms round up to 0.1 s with all planned events in the denominator. An empty p95 is unattained or inapplicable. Transmission time is summed across all sites and clients over four hours, divided by four. Retry, probe and reopen counts span those same four hours. Payload occupancy describes the original outer uplink capacity before optional suffixes. Reserved slots, actual TX, radio wake time and energy are different quantities.

The reporter checks offer signatures, the 240 previous control records, receipt and listener accounting, and exact equality of ordinary traffic outcomes within each ATAK-off/on pair. Optional packets use spare capacity and keep the incumbent loss draw on extended frames. This models ideal isolation. Separately compare each schedule with stock. The protection check requires no extra alarm miss in that run and at most one percentage point lost in one-minute ordinary receipts, timely readings or regional reach. Also check 99% confirmation by close. Use [simulator verification](loracell-simulator-verification.md) for interpretation. These trials cannot establish payload-dependent RF loss, energy demand, live handover reliability, Android interoperability or firmware timing.

## Mobile gateway study

The [mobile methods](five-second/mobile-methods.md) apply with C's five-second position plan, two 2.5 s message passes and staggered feeder. Use six eight-person packs, 48 native field companions and a native desk. Each moving tower has one SF9 access and one SF7 feeder radio. Two fixed gateways reach the desk directly. Regenerated municipal loads are checked for pairing but do not compete for the direct dispatch path. Normal and degraded loss run on seeds 61305, 61319, 61330, 61342, 61343, 61353, 61356, 61359 and 61501–61504. Each run scores 120 of 140 minutes, including 816 addressed turns, 25,920 scheduled fixes plus 12 transition fixes, 36 points for eight recipients each, 624 directed tracks, 24 pack transfers and 18 tower crossings with two leaders apiece.

Overlap is usable old-gateway time after a planned boundary crossing. Retain the old gateway within 75 m for 0, 5, 10, 20 or 30 s with distance and fading penalties. Send through one gateway per turn. New service takes 10 s normal or 30 s degraded. A shorter hold leaves a gap after release. A longer hold can retain a weaker link even once the new gateway is ready. This assumes planned motion, preauthorization and shared custody state. Recovery measures the desk's first receipt of a position born at or after crossing. It includes fix and queue delay. An early fix can precede a later outage. The switch metric waits for both leaders. The previous normal per-run goal is leader p95 below 15 s. Report degraded values descriptively. Addressed sender receipt p95 targets are below 15 and 25 s, respectively.

- **control** replays optimized C with only the hold duration varied.
- **handover** spends two local downlink slots on one repeat grant at a crossing outside muster, advances a fresh scheduled leader fix into idle turns and allows one more idle custody copy for recently crossed leaders.
- **points** reoffers each received point in spare local echo space after 5 and 20 s. No listener feedback is assumed.
- **both** combines those changes. The individual policies are evaluated at 0 and 30 s.
- **priority** also lets a leader repeat a point once in an unused mail slot after 35 s. During the first 45 s after crossing, the second upstream feeder slot of each pass favors a fresh leader position or its pending custody repair. The other slot keeps normal selection. All transmissions count. Each custody window stays eight deep.

Three full policies × five holds plus two isolated policies × two holds, with two RF cases and twelve seeds, give 456 runs. Eight additional tests suppress returned receipts at the endpoints. These are exploratory comparisons with reused seeds, including cases that informed tuning. Verify gateway coverage, radio isolation and timing on a bench before drawing field conclusions.

© 2026 Jonathan Yantis. Original documentation and code MIT. Original simulation data CC BY 4.0. See [provenance](../PROVENANCE.md).

## Selecting a fixed 5 s queue

A follow-up on the same offers compares three queue policies. Each covers all 60 primary cases plus four overload cases. The pilot control reproduces its first-delivery and receipt histograms. Both alternatives are also tested with shared ATAK at the original native retry interval of 10 s, plus one suppressed-receipt run each. The extra 320 observations and two negative controls are reported under `balance/results` by the fixed replay script. The candidates use the same routes and seeds that motivated the policy, so the comparisons describe this suite.

- **pilot** retains the previous 5 s order. Urgent traffic has an expedited queue with one slot at the head of a new parcel. Ordinary timed retries can come first.
- **idle** leaves that order in place. Only when the existing scheduler would return no parcel can a live outstanding group parcel use the slot after 5 s, or a DM or receipt after 10 s. A sensor-only parcel gets no additional early retry. This uses the same ordinary rule as guard5 above. A real retransmission resets the link send timestamp. The receiver still has to return its custody report. DM delivery reopens, receipt probes, ATAK retry timing, attempt caps, expiry and delayed copies keep their original settings.
- **balanced** is the priority bypass experiment. A ready expedited item can pass an early routine retry when the window is open. A due urgent parcel or 20 s timeout stays ahead. An extra idle copy is limited to one per outstanding sequence and favors urgent traffic, then groups.

For the fixed pilot, `five_second_queue` identifies the selected rule. The 10 s comparison keeps the stock layout and unmodified selection. Run `make simulate` for a municipal pair or `python3.11 -B tools/simulate.py pilot run --config configs/pilot/shared.json --load municipal --graph ring --seed 61305` to add shared ATAK. The prior [five-second tables](five-second/service.md) remain a historical reference. The full fixed replay script reruns both editions. These queue changes do not change the mobile simulation.

The additional observer times first arrival per intended regional listener. `urgent95_s` times the sender receipt for a priority DM. `alarm95_s` times critical sensor arrival at its destination. Each has its own planned denominator. The 384 alarms and 384 priority messages per run are separate from ordinary conversation turns. All deadline checks include undelivered plans.
