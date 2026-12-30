# Roaming during mixed QK Cell service

Offline scheduling experiment · Jonathan Yantis · MIT · [Derived results](qk-mobility.csv) CC BY 4.0

**Prefer SR when a visitor is likely to stay and talk to people there.** A strong SR signal alone was a poor reason to move a quiet sensor. In the staggered trial with 270 extra planned visitor posts per venue-hour, moving the visitors saved 444 transmitter-seconds/h across MR and LR. SR used 163 more. The net saving was 280 transmitter-seconds/h across 24 sites, including client transmissions. The number of timely messages increased much more than the number eventually received.

The comparison holds the [experimental mixed frame](qk-reply-roaming.md) fixed. The control keeps the same moving clients on their original MR or LR. All modes use the same vacant-position borrowing and the same 30-second standby and 90/180-second active timers. [Frozen v1](qk-cell-v1.md) is unchanged. This study makes no hardware, regulatory, firmware or timing qualification claim.

## Where capacity comes back

Six branches each have one SR venue, an LR relay and an MR core. Six more MR sites are independent IP hubs. Three venues have IP and three use a two-radio extension with an 8,000 B/s local BLE bridge. All six LR links to the core use radio. The IP and radio variants change the **SR attachment only**. All towers have independent PPS. Each four-hour run has 1,296 participants producing 103,680 sensor readings plus weather, event and regional multicast and six-turn private conversations.

The base demand is 1,152 / 96 / 36 planned private posts per SR / MR / LR tower-hour. The busy case raises it to 1,800 / 144 / 54. The additional offered rate below is per branch, averaged over four hours and concentrated into two visits. Each extra dialogue pairs one traveler with a resident of the venue. Replies wait for the prior message to be decoded and then for a 5–90 second human delay. A missed turn can suppress all the following turns.

| Extra posts/h per branch | Visitor posts within 10 s, stay → roam | Within 60 s, stay → roam | Whole-region first private decodes/h, stay → roam |
|---:|---:|---:|---:|
| 180 | 27.00% → 54.78% | 83.74% → 93.78% | 9,203 → 9,198 |
| 270 | 23.37% → 51.60% | 76.24% → 91.74% | 9,735 → 9,738 |
| 360 | 20.08% → 49.45% | 69.85% → 89.94% | 10,270 → 10,274 |

These staggered rows use 60 seconds of replay history at 180 posts/h (eight seeds), and 180 seconds at 270 and 360 (four seeds). The four-seed 60-second policy reached 91.39% and 89.06% within a minute at those higher rates. At 270, the three-minute policy ranged from 90.82% to 92.97% across seeds. The paired control ranged from 74.44% to 77.62%.

As an illustrative service target, require 90% of planned visitor messages inside one minute and 98% of visitor conversations complete within an hour. With the 60-second history the highest passing staggered points were **60 and 270 extra posts per branch-hour** for stay and roam. That difference amounts to 1,260 extra planned posts/h across the six venues at that target. The next points, 90 and 360 respectively, missed. This is a coarse load sweep, specific to the visitor traffic and timing. It does not establish a regional saturation rate or a guaranteed multiplier.

### Who paid at 270 posts/h

| Resource across the whole region per hour | Stay | Roam with 180 s history | Change |
|---|---:|---:|---:|
| MR client TX seconds | 696.8 | 587.3 | −109.5 |
| MR tower TX seconds | 1,831.5 | 1,730.8 | −100.7 |
| LR client TX seconds | 539.0 | 405.5 | −133.5 |
| LR tower TX seconds | 1,905.7 | 1,805.6 | −100.2 |
| SR clients and towers TX seconds | 1,973.5 | 2,137.0 | +163.5 |
| All transmitter-seconds | 6,946.6 | 6,666.2 | −280.4 |

MR and LR used about 1,020 fewer physical downlinks/h combined. SR used 428 more. Private records carried on radio backhaul fell from 3,468 to 2,051 per hour including retries. These are transmissions and forwarding work, not unique messages. Sums count each transmitter, including collisions and concurrent operation in different cells. Guards, listening, BLE and QK carrier timing are outside those totals. The change frees about 47 transmitter-seconds per branch-hour on average. A retained home seat is still reserved. Only spare opportunities already usable by the schedule can serve other traffic.

At this load, network-wide ten-second delivery rose from 49.08% to 53.14% of planned turns. Six-turn completion was 98.84% and 98.90%. Visitors' own conversations changed from 99.01% to 98.90% complete. Readings reaching a core by run end changed from 98.38% to 98.36%, and readings received in less than three minutes from 81.19% to 81.24%. Mobile multicast receptions fell from 99.78% to 99.60%. Regional, weather and event reception with roaming were 99.30%, 99.08% and 99.27%. These small changes do not demonstrate equivalence.

With **no extra visitor chat**, the eight-seed staggered 60-second policy instead added 41 transmitter-seconds/h, reduced sensor freshness from 81.75% to 81.44% and changed regional private throughput by less than one message/h. An admission decision should account for the expected traffic destination, duration and available downlink and trunk service.

## Handling arrivals and departures

* Each venue starts with 96 residents. In staggered service 12 MR and six LR users per branch make two visits lasting about 24–52 minutes. In the crowd case, 24 MR and 12 LR clients arrive within a minute twice and stay about 43 minutes. The ordinary ceiling is 112, including outstanding offers. The SR grants at most one new offer every 30 seconds. A sensitivity case permits 120 occupants.
* Clients observe noisy synthetic margins with correlated fading. Entry requires two observations with at least 8 dB SR margin and within 3 dB of home, or a weak home with a viable SR. The normal scan interval is 30 seconds. Exit accelerates below 6 dB SR margin when home has at least 4 dB. A 90-second cooldown yields to a weak serving link. The baseline uses the same moving paths.
* The home seat remains available for return. On a row with an idle home primary the home tower rotates one control-only opportunity among away clients. A confirmation can take priority. The model charges a 48-byte request or 32-byte confirmation and blocks the same client on its old link for that beat. Both towers coordinate over the ordinary backhaul. No application transmission on the new cell is allowed until fresh target admission and timing are assumed verified. The old source-only exit alternative stranded staggered users below usable SR margin for 16% of their time in the first four seeds. The home poll and earlier exit reduced that to about 1.5%.
* Under crowd pressure, spread optional entry by home seat over twelve 30-second groups before the first request. Leave returns ungated. This is deliberately slower than open entry and can defer a visitor by almost six minutes per cycle. It needlessly reduces offload under light demand.

At 180 extra posts per venue-hour with simultaneous arrivals, eight seeds gave the following results. The MR and LR columns in the data include all sites of that type. The starts include returns and repeated attempts.

| Policy | Starts / 4 h | Completed moves / 4 h | Visitor posts by 10 s | By 60 s | Network TX s/h |
|---|---:|---:|---:|---:|---:|
| Stay | 0 | 0 | 25.29% | 81.12% | 6,742 |
| Normal entry, 60 s history | 2,835 | 436 | 32.57% | 77.77% | 6,974 |
| Spread entry, 60 s history | 811 | 436 | 36.52% | 86.66% | 6,714 |

Spread entry saved 84 MR/LR transmitter-seconds/h against stay. SR spent another 56. Mobile multicast reception changed from 99.87% to 99.60% and sensor freshness from 81.90% to 81.64%. The spread rule reached only 89.82% within a minute even at 90 extra posts/h, compared with 91.96% at 60. Raising the seat cap to 120 at 180 extra posts/h increased time below usable SR margin to 2.28% in four seeds, compared with 1.15% for 112 in those same seeds. The 120-seat case gave 85.70% within a minute. Under the busy base mix, spread entry at 90 extra posts/h reached 83.65% vs 81.38% staying home. A busy venue should be able to pause entry.

Across the first four staggered seeds at 180 extra posts/h, one-minute visitor delivery changed from 82.94% to 93.98% with all radio extensions, 83.85% to 94.13% with hybrid backhaul and 84.25% to 93.86% with IP at every SR. The normal entry and 60-second history policy used unchanged frame geometry, including silent intervals for unused radio links.

## Protecting private messages in transit

Use one serving generation and stable message IDs. Buffer client work during the switch. On a successful move, expire old slot and repair authority, keep the original message expiry and rebind paging and subscriptions. Redirect traffic arriving on a stale route and forward unsent work and repairs over the ordinary backhaul. A device's confirmation can also carry a high-water mark and a 32-bit receive bitmap. Replay recently addressed private work missing from that bitmap. Suppress duplicates at the endpoint. This is a proposal for resuming service. Only a requested end-to-end receipt should verify delivery to a sender.

In a separate crowd stress test each accepted offer triggered a private message to the traveler and a 30-second private downlink blackout for that receiver. Control could still operate. Count the first three hours of offers with a full hour to observe each message. Each policy generates a different number of attempts and some offers do not lead to a switch. Retain both populations.

| Handling | Delivered for completed moves | Within 60 s on completed moves | Delivered for all offers |
|---|---:|---:|---:|
| Drop old queue | 683 / 1,286 (53.11%) | 20.45% | 1,802 / 2,443 |
| Redirect, forward unsent and repair requests | 883 / 1,292 (68.34%) | 33.20% | 1,984 / 2,423 |
| Add 60 s reconciliation | 1,277 / 1,284 (99.45%) | 52.18% | 2,337 / 2,382 |
| Add 180 s reconciliation | 1,287 / 1,289 (99.84%) | 52.99% | 2,333 / 2,345 |
| Spread entry and 180 s reconciliation | 1,335 / 1,345 (99.26%) | 60.97% | 1,623 / 1,644 |

The 180-second rule forwarded 1,065 private records in the four unspread trials including 77 already heard. The 60-second rule forwarded 988 including 69 already heard. The simulation treats a 32-item confirmation snapshot as accurate, retains pending items and exposes recent sent items for a bounded time. It does not prove that each tower has enough RAM or that a bitmap covers arbitrary bursts. Use a bounded history indexed by recipient sequence, reject stale generations, and provide a fallback for wrap or overflow. Only hand off best-effort multicast when the destination already has a branch for that publication. Continue regular sensor sampling without a receipt exchange. These measures rely on contact with the previous owner. [Tower outages and recovery](qk-infrastructure.md) are a separate experiment.

## Reproduction and interpretation

The [simulator](../tools/qk_mobility.py) runs 84 policy and workload combinations, 376 trials, 1,504 simulated region-hours. The first four seeds screen policies. Four more seeds extend the main 0 and 180 cases. Repeated scenarios share movement, peers and offered work by seed. RF draws and subsequent replies can diverge. No listener or packet independence is assumed.

```sh
python3 -B tools/qk_mobility.py --study --workers 6 > /tmp/qk-mobility.csv
python3 -B tools/qk_mobility.py --case crowd --modes stay resume spread spread180 --extra 180 --workers 4
python3 -B tools/qk_mobility.py --case crossing --modes cut forward resume extend --extra 0 --workers 4
python3 -B -m unittest discover -s tools -p 'test_qk_mobility.py'
shasum -a 256 -c docs/qk-cell-v1.sha256
```

CSV counts are pooled. Fields ending in `_s_h` are per network-hour. `served_h` counts first private decodes during the entire run, including probes in the crossing case only. Timing and conversation percentages count all planned turns for openers in the first three hours, with an hour to finish each dialogue. `visit` is extra traffic, `ordinary` is underlying demand, and `mobile` includes either traveling endpoint. Losses suppress unborn replies. `rx_near` and `tx_near` count submitted posts in the minute centered on a move, while `straddle` conditions on work still pending at a switch. Empty percentages have no denominator. Multicast counts intended listener receptions and sensor counts include end-of-run backlog.

Assume 5% trunk erasures, four custody ACK opportunities, 100 ms IP, six consecutive missed grants for weak users every half-hour and no link gain. Control requests and confirmations use ordinary 40-byte objects except for the home poll. Offer replies consume data downlinks. The experiment assumes verified context changes, a reliable ownership decision, discovery and vacancy indication in existing control space, a conflict-free scan opportunity and no extra wire cost for the receive bitmap. The mobile path, admission error rates and target grant visibility are synthetic. Cross-cell interference, finite forwarding storage, route convergence delays, receipt completion and energy cost need separate checks.
