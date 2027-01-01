# Mobile service on a 36 km corridor

> Archived 10 s service study. See the [current mobile results](../../capacity/highway.md) and [archive notes](index.md).

**Bench candidate** · Use three elevated LR cells, retain the local SR cells at stops and allow up to 16 visiting clients per LR site. Test a 10 s public ID interval along the busy road. On eight additional mixed routes this configuration returned **4,596 of 4,608** DM receipts within the deadline. Only 3,691 returned within three minutes. Synchronized convoys remain a failure case.

[Operator datasheet](../../../DATASHEET.md#mobile-service) · [Placement trials](highway.csv) · [Advertisement trials](capacity-ads.csv) · [Reproduce](#reproduce)

## What the numbers mean

All 568 four-hour runs use the ordinary home-approved roaming model with a **10 s beat**, 30 ms guards and a healthy 24-site, 28-radio ring. Each has 352 residents. The 24 visitors come from another network. Four original residents stay at each converted site. The layout reuses selected quiet access radios and their original feeder appointments. The other sites retain their calendars. Adding an LR radio while retaining an SR radio at that same site would require a different trial.

- Score conversations opening in the middle two hours. Count all six planned messages, including blocked replies. Confirmation requires the original sender to receive the endpoint's receipt before one hour from the opener. The three-minute column also requires that receipt within 180 s of the individual message. A subsequent cell can deliver a pending receipt.
- A handoff starts when the client selects a target. It finishes when the activation reaches the client and the new binding takes effect. Missed visits with no decoded target cannot start a handoff. Abandoned and unfinished attempts count against completion. Lost traffic during discovery still counts. A high DM percentage can coexist with long interruptions.
- Offered resident conversations, visitor conversations and sensor counts are matched within each experiment. RF and scheduling draws can diverge when clients compete. Eight random seeds are eight simulated regions, not thousands of independent road trials. The operator should check both pooled receipts and how many runs cleared 99%.

## Where to place LR radios

The first 208 runs compare cells and service calendars. Three LR cells at sites 8, 10 and 9 are spaced 12 km apart. Additional candidates are 13, 12 and 14. The distance is along a repeating route. It is not an RF radius. In this test each vehicle offers the same DM count and travels at 120 km/h unless noted. Every row in this table covers 4,608 DMs over eight runs.

| Road cells | Confirmed | By 180 s | Handoffs completed | Downlink slots used |
|---|---:|---:|---:|---:|
| 2 LR | 99.78% | 77.34% | 98.40% | 84.3% |
| 3 LR | 99.91% | 79.95% | 99.30% | 81.3% |
| 4 LR | 99.91% | 81.45% | 99.28% | 75.0% |
| 6 LR | 100.00% | 81.49% | 99.46% | 69.2% |
| 3 LR and 3 MR | 99.87% | 73.57% | 96.85% | 68.5% |

Three LR sites had 3,978 handoff attempts and six had 7,597. Adding a fourth site offers room for more downlinks at a localized bottleneck. Select it using measured coverage and queue pressure. Three sites returned 4,608/4,608 at 100 km/h and 4,607/4,608 at 130 km/h. With 3 dB more loss at 120 km/h, they returned 4,594/4,608 and only 98.62% of attempted handoffs completed. There is no measured speed rating.

**SR at stops.** With 12-minute stops every 72 km, moving to SR after 60 s stationary raised three-minute confirmation from 83.20% to 84.29% and increased handoff attempts from 2,973 to 3,972. In a separate eight-stationary, sixteen-moving comparison, giving SR preference cut stationary time bound to the large cells from 93.30% to 1.02%. The all-visitor three-minute rate rose from 82.92% to 86.59%, while eventual confirmation fell from 99.96% to 99.72%. Keep LR available when no usable local cell is heard.

This placement experiment uses three planned scan times, with each terminal trying one of three lanes at each time. It budgets 24 bytes per announcement. The following experiment replaces this fixture with actual 18-byte site messages, different traffic and a different scanning calendar. Compare policies within each experiment.

## A two-bit capacity hint

The optional [B3 site announcement](../../../tools/loracell_site_beacons.py) puts pressure in bits 9–10 of the 16-bit network field, leaving all nine network bits, the admission flags and eight cell IDs intact. Unused upper bits must be zero. B1 and B2 still decode as unknown load. The default encoder remains B2. Older readers that check the revision need an upgrade to understand B3. A public hint never approves a join or supplies trusted timing.

| Value | Condition, highest first | Client action with guarded selection |
|---|---|---|
| 3 | Visitor limit reached | Skip a new attachment while the report is fresh |
| 2 | At least 5/6 of visitor seats or 95% of downlinks used | Subtract 3 dB from the candidate score |
| 1 | At least 2/3 of visitor seats or 84% of downlinks used | Subtract 1 dB |
| 0 | Below both thresholds | Use measured signal |

The tower counts existing bindings and pending offers once per visitor. Downlink use covers the last 36 opportunities, including repeats. The current connection receives no load penalty. Ignore load after 30 s. Expire signal estimates after two intervals, bounded to 30–120 s. Require two observations and a 4 dB advantage to replace a recently heard LR cell. Avoid returning to the previous tower for 120 s while the current signal is at least −110 dBm. A missing or unusable link allows earlier recovery. A stopped client prefers a heard SR site after one minute. The tower checks its actual capacity again on admission.

One announcer sends 18 bytes at SF8 in a 100 ms appointment. Two pressure bits add **zero bytes and zero RF airtime**. These visits use the final 300 ms gap, with up to three staggered public positions. The earlier [single-window discovery study](../../loracell-site-beacons.md) reserved only the first position. Three SR stops share a second center, each transmitting once every 30 s. A stopped handset chooses one center at a time. TX and local reservation below are per LR site. The separate SF10 authorization cue and all retries count in the packet runs.

| Interval | TX s/h | Local slot s/h | Signal only | Strong load bias | Guarded bias |
|---|---:|---:|---:|---:|---:|
| 10 s | 10.00 | 36 | 99.72% | 99.78% | 99.59% |
| 20 s | 5.00 | 18 | 99.76% | 99.72% | 99.76% |
| 30 s | 3.33 | 12 | 99.09% | 99.63% | 99.35% |
| 60 s | 1.67 | 6 | 99.52% | 99.63% | 99.78% |
| 120 s | 0.83 | 3 | 99.65% | 99.63% | 99.76% |

These development runs use a **12-visitor cap** and 4,608 DMs per percentage. At 10 s, penalizing even the serving cell by 3, 7 or 10 dB reduced denied requests from 928 to 195 but raised returns within two minutes from 237 to 381. Guarded selection brought returns down to 166. At 120 s it confirmed 99.76% but completed only 89.11% of handoffs. Confirmation alone can favor stale information.

Increasing the cap to **16** with guarded selection at 10 s brought confirmation to 4,600/4,608 on these development seeds. It cleared 99% on eight of eight runs, compared with seven at 20 s and six each at 30 s and 60 s. A further trial requiring two strong SR observations and giving up after two unanswered requests returned 4,589/4,608 and completed only 87.92% of handoffs. Keep the ordinary backoff and full home exchange.

## Test on eight additional seeds

The following rows use the same 16-visitor limit and include all 4,608 planned visiting DMs per row. **Mixed** combines four stationary clients, six moving at 40–60 km/h, eight at 90–130 km/h and a six-vehicle platoon at 110 km/h. Some make 2–6 minute stops. **Highway** disperses all 24 at 120 km/h. **Convoy** starts them together on the same route at that speed. These are synthetic trips with different activity levels. The highway test here includes obstructions and bursts missing from the simpler placement experiment.

| Traffic | Hint | Interval | Confirmed | By 180 s | Handoffs | Runs ≥99% DM |
|---|---|---:|---:|---:|---:|---:|
| Mixed | Signal only | 10 s | 99.52% | 80.45% | 94.78% | 6/8 |
| Mixed | Guarded | 10 s | **99.74%** | 80.10% | 95.07% | **8/8** |
| Mixed | Guarded | 20 s | 99.65% | 79.64% | 93.27% | 7/8 |
| Highway | Signal only | 10 s | 99.52% | 76.82% | 99.49% | 6/8 |
| Highway | Guarded | 10 s | 99.44% | 76.11% | 99.50% | 6/8 |
| Highway | Guarded | 20 s | 99.28% | 75.78% | 98.34% | 4/8 |
| Convoy | Signal only | 10 s | 98.87% | 65.10% | 95.11% | 4/8 |
| Convoy | Guarded | 10 s | **98.57%** | 67.47% | 94.56% | 3/8 |
| Convoy | Guarded | 20 s | 98.39% | 66.82% | 92.12% | 3/8 |

With guarded selection at 10 s, mixed traffic saw 3 denials against 21 and 179 immediate returns against 254. Of 3,653 attempts, 3,473 completed. The longest completed handoff anywhere in these runs took 490 s. Five clients across eight runs accounted for the 12 unconfirmed messages. A conversation opened in motion can finish at a stop. Of 2,400 messages in conversations opened at highway speeds in the mixed sample, 2,399 confirmed and 1,850 confirmed within three minutes. Use the all-highway row for continuous driving.

**Limits of load steering.** In the convoy, guarded selection reduced denials from 3,762 to 2,770 and lost 14 more receipts than signal-only selection. Raising the cap from 16 to 24 eliminated denials but yielded 4,499/4,608 confirmations and 12,688 colliding requests. The eight seeds were reused for a follow-up experiment with 0–40 s initial request jitter on cold starts and healthy LR departures. Colliding convoy requests fell from 8,993 to 8,606. The gain was one receipt, while mixed confirmations fell from 4,596 to 4,573. Leave that delay disabled. For a known vehicle column, test a separate schedule for group arrival before offering a service level.

### Impact on other clients

Matched resident-only controls use the same three LR calendars and public visits. These counts compare them with mixed traffic, 10 s IDs and guarded selection on the eight additional seeds. Resident confirmation fell by 0.026 percentage points. Localized and latency-sensitive costs were larger.

| Metric | Residents only | With visitors |
|---|---:|---:|
| Resident DM receipts | 110,729/111,156 | 110,700/111,156 |
| Resident DMs delivered in 10 s | 49.51% | 48.94% |
| Receipts touching a converted site | 99.90% | 99.83% |
| Routine readings at sink | 98.38% | 98.34% |
| Alarms within 180 s | 3,070/3,072 | 3,071/3,072 |
| Group listeners reached in 60 s | 87.19% | 86.33% |
| Group listeners reached eventually | 99.61% | 99.35% |
| LR downlink slots occupied | 66.19% | 77.21% |

Each LR site retains four resident seats. Peak visiting occupancy was 16, or 20 total out of 32. The busiest LR radio used 608.02 s of the modeled 1,800 s rolling hourly TX budget, including control and the feeder. Regional peak was 1,083.78 s. Downlink use counts occupied positions, including copies, across all four hours. The 16-item source queues recorded 38 overflow events against 32 in controls. These counters include retries. A free TX budget cannot make a half-duplex receiver listen in two slots at once.

## Client model and limits

The [client model](loracell_capacity_ads.py) moves on a continuous route sampled each 10 s, including while admission is pending. Four visitors are silent, twelve are casual and eight are active. Every hour, sixteen of 48 six-turn conversations start in one five-minute interval. Subsequent replies depend on actual delivery. Randomly assigned talkers and quiet clients all move and seek service according to their own trip. No vehicle location feed is added to the DM load.

- Use the repository's [range curves](../../../tools/qk_coverage.py), separate client-to-site offsets, common time-correlated shadow, 20% probability of 12 dB obstruction per client, 3 dB weaker uplink and independent packet draws. The second experiment also attenuates both directions across 450 m and 800 m road segments by 16 and 22 dB. These are synthetic propagation assumptions.
- Clients hear only successfully decoded IDs. Only one channel is listened to at a time. Moving clients monitor scheduled public visits. At a stop they spend three of four first positions looking for SR. The model assumes clients know the regional scan calendar. It does not measure first-ever discovery, actual battery draw, Doppler, adjacent-channel rejection or unsynchronized external interferers.
- The [calendar](loracell_highway.py) leaves feeder appointments intact. Each converted cell reserves two open SF10 request positions and two scheduled contact positions per beat, three data downlinks with returns, six shared data uplinks and profile-specific primary positions. Simultaneous open requests collide. Missed offers, full sites, expiry and retries consume time. No shortcut reauthorization is enabled. The current cell can continue to serve during authorization only when the radio path works and the handset is free.
- Early development runs omitted recovery turns after changing a site's role. The corrected calendar reserves a recovery map and three protected alarm opportunities. A second fix reclaims expired entries from the 64-ID duplicate cache and counts any live overflow. Only corrected runs appear in the tables.
- [Public mobility evidence](../../loracell-mobility/mobility-evidence.md) motivates uneven traffic, missed discovery and common outages. It does not establish their local probabilities. Before relying on these numbers, log consented drives with attempt counts including misses, IDs heard per scan, pressure and age, handoff start and activation, time with no usable tower, packet direction, retries and returned receipts. Compare matched routes with different antenna placements and retain failed trips.

## Reproduce

The two CSVs hold every seed, denominator, control and stress variant. The code uses MIT and the original simulation data use CC BY 4.0. Credit Jonathan Yantis. Run from the repository root with Python 3.11.

```sh
PYTHONPATH=tools python3.11 -B docs/archive/ten-second/loracell_mobile_sweep.py --root docs/archive/ten-second
PYTHONPATH=tools python3.11 -B docs/archive/ten-second/loracell_mobile_sweep.py --rerun highway --root artifacts/local/new-drive --workers 8
PYTHONPATH=tools python3.11 -B docs/archive/ten-second/loracell_mobile_sweep.py --rerun capacity-ads --root artifacts/local/new-drive --workers 8
PYTHONPATH=tools python3.11 -B docs/archive/ten-second/loracell_mobile_sweep.py --root artifacts/local/new-drive
```

The [sweep](loracell_mobile_sweep.py) lists development and additional seeds separately. `signal` ignores load, `load` applies the strong bias, `guard` protects the current cell, `steady` cuts retries early and `paced` adds initial jitter. `express` and `platoon` correspond to highway and convoy. Use `policy=empty` for matched controls. Pool counts before rounding. `starts` and `switched` refer to moves begun in the two scored hours. `bounce` counts returns within 120 s by activation time. `before_leg_end` excludes proofs received on a later lap or after a stop. Radio use, collisions and denials include the warm-up and drain hours.
