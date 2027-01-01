# Mobile service on a 36 km corridor

**Test three LR cells first.** With 16 visitor positions per LR site and an ID every 10 s, the simulated network confirmed **4,579 of 4,608** messages from dispersed traffic at 120 km/h. Moving in a convoy dropped that to 4,568. The difference in latency was larger. At three minutes the two groups were still waiting for 932 and 1,399 receipts respectively. No speed is field-qualified.

[Operator datasheet](../../DATASHEET.md#mobile-service) · [Placement trials](highway.csv) · [Advertisement trials](capacity-ads.csv) · [Reproduce](#reproduce)

## What the numbers mean

The 568 four-hour trials use [five-second service](../../configs/pilot/municipal.json), 30 ms guards and ordinary home approval on a healthy 24-site, 28-radio ring with 352 residents. Visitor trials add 24 clients from another network. Each converted site keeps four residents. Selected quiet access radios take on the new roles. Running an additional LR radio alongside an existing SR cell would require a separate trial.

**Schedule checks.** Every row carries the municipal profile hash, 5 s service, idle repair, 10 s control and guard duration. The [simulator](../../tools/loracell_highway.py) checks the actual turns on all 18 frame shapes. Each outer feeder has two slots each way, five seconds apart. The SR and replacement MR/LR access passes begin at 1.550 and 6.550 s. Paired downlinks begin at 3.175952 and 8.175952 s. A converted site's extra access turns, return slots, contact exchanges, recovery and radio guards must fit around the feeder and clear the final 300 ms. Different sites using the same offset keep separate receipt mappings.

The [old calendar](../archive/ten-second/index.md) is excluded from these tables. The [HTV4 replay](firmware-replay.md) covers fixed service separately. The driving model uses Python throughout.

- Score conversations opening in the middle two hours. Count all six planned messages, including blocked replies. Confirmation requires the original sender to receive the endpoint's receipt before one hour from the opener. The three-minute column also requires that receipt within 180 s of the individual message. A subsequent cell can deliver a pending receipt.
- A handoff starts when the client selects a target. It finishes when the activation reaches the client and the new binding takes effect. Missed visits with no decoded target cannot start a handoff. Abandoned and unfinished attempts count against completion. Lost traffic during discovery still counts. A high DM percentage can coexist with long interruptions.
- Offered resident conversations, visitor conversations and sensor counts are matched within each experiment. RF and scheduling draws can diverge when clients compete. Eight seeds represent eight simulated regions. Messages in the same trip share conditions. The operator should check both pooled receipts and how many runs cleared 99%.

## Where to place LR radios

The first 208 runs compare cells and service calendars. Three LR cells at sites 8, 10 and 9 are spaced 12 km apart. Additional candidates are 13, 12 and 14. The distance is along a repeating route. It is not an RF radius. In this test each vehicle offers the same DM count and travels at 120 km/h unless noted. Every row in this table covers 4,608 DMs over eight runs.

| Road cells | Confirmed | By 180 s | Handoffs completed | Downlink slots used |
|---|---:|---:|---:|---:|
| 2 LR | 99.91% | 79.23% | 98.84% | 83.60% |
| 3 LR | 99.96% | 80.69% | 99.35% | 80.78% |
| 4 LR | 99.98% | 84.14% | 99.34% | 74.51% |
| 6 LR | 99.96% | 85.05% | 99.71% | 69.02% |
| 3 LR and 3 MR | 99.96% | 75.65% | 97.02% | 68.34% |

Three LR sites triggered 3,990 handoff attempts. Six triggered 7,639 with the same 4,606 receipts. A fourth LR site improved three-minute confirmations by 3.45 percentage points. Add one where measured coverage or downlink contention justifies it. Three LR sites also returned 4,606/4,608 at both 100 and 130 km/h. Another 3 dB of loss at 120 km/h reduced this to 4,604, with 98.80% of attempted handoffs completed.

**SR at stops.** On a route with 12-minute stops every 72 km, preferring SR after one minute stationary raised three-minute confirmation from 83.31% to 86.11%. Handoff attempts rose from 2,985 to 3,987. With eight stationary and sixteen moving visitors, an SR preference cut the stationary share of time attached to LR from 93.28% to 0.98%. Three-minute confirmation rose from 84.92% to 88.09%. Keep LR available when no usable SR cell is heard.

This placement experiment uses three planned scan times, with each terminal trying one of three lanes at each time. It budgets 24 bytes per announcement. The following experiment replaces this fixture with actual 18-byte site messages, different traffic and a different scanning calendar. Compare policies within each experiment.

## A two-bit capacity hint

The optional [B3 site announcement](../../tools/loracell_site_beacons.py) puts pressure in bits 9–10 of the 16-bit network field, leaving all nine network bits, the admission flags and eight cell IDs intact. Unused upper bits must be zero. B1 and B2 still decode as unknown load. The default encoder remains B2. Older readers that check the revision need an upgrade to understand B3. A public hint never approves a join or supplies trusted timing.

| Value | Condition, highest first | Client action with guarded selection |
|---|---|---|
| 3 | Visitor limit reached | Skip a new attachment while the report is fresh |
| 2 | At least 5/6 of visitor seats or 95% of downlinks used | Subtract 3 dB from the candidate score |
| 1 | At least 2/3 of visitor seats or 84% of downlinks used | Subtract 1 dB |
| 0 | Below both thresholds | Use measured signal |

The tower counts existing bindings and pending offers once per visitor. Downlink use covers the last 36 opportunities, including repeats. The current connection receives no load penalty. Ignore load after 30 s. Expire signal estimates after two intervals, bounded to 30–120 s. Require two observations and a 4 dB advantage to replace a recently heard LR cell. Avoid returning to the previous tower for 120 s while the current signal is at least −110 dBm. A missing or unusable link allows earlier recovery. A stopped client prefers a heard SR site after one minute. The tower checks its actual capacity again on admission.

One announcer sends 18 bytes at SF8 in a 100 ms appointment. Two pressure bits add **zero bytes and zero RF airtime**. These visits use the final 300 ms gap, with up to three staggered public positions. The earlier [single-window discovery study](../loracell-site-beacons.md) reserved only the first position. Three SR stops share a second center, each transmitting once every 30 s. A stopped handset chooses one center at a time. TX and local reservation below are per LR site. The separate SF10 authorization cue and all retries count in the packet runs.

| Interval | TX s/h | Local slot s/h | Signal only | Strong load bias | Guarded bias |
|---|---:|---:|---:|---:|---:|
| 10 s | 10.00 | 36 | 99.50% | 99.85% | 99.80% |
| 20 s | 5.00 | 18 | 99.80% | 99.87% | 99.76% |
| 30 s | 3.33 | 12 | 98.98% | 99.39% | 98.74% |
| 60 s | 1.67 | 6 | 99.65% | 99.39% | 99.80% |
| 120 s | 0.83 | 3 | 99.54% | 99.44% | 99.28% |

These development runs cap visitors at **12 per site**. Each percentage covers 4,608 DMs. With 10 s IDs, the strong bias penalized even the serving cell by 3, 7 or 10 dB. Denials fell from 893 to 209, but rapid returns rose from 283 to 495. Guarded selection recorded 256 denials and 220 returns.

With **16 visitors** and guarded selection, 10 and 20 s IDs both cleared 99% on eight of eight development runs. The 10 s option returned 4,598 receipts, three fewer, with faster three-minute confirmation (81.32% vs 79.90%) and better handoff completion (94.76% vs 93.62%). Requiring two strong SR observations and giving up after two unanswered requests cut completion to 88.99%.

## Test on eight additional seeds

The following rows use the same 16-visitor limit and include all 4,608 planned visiting DMs per row. **Mixed** combines four stationary clients, six moving at 40–60 km/h, eight at 90–130 km/h and a six-vehicle platoon at 110 km/h. Some make 2–6 minute stops. **Highway** disperses all 24 at 120 km/h. **Convoy** starts them together on the same route at that speed. These are synthetic trips with different activity levels. The highway test here includes obstructions and bursts missing from the simpler placement experiment.

| Traffic | Hint | Interval | Confirmed | By 180 s | Handoffs | Runs ≥99% DM |
|---|---|---:|---:|---:|---:|---:|
| Mixed | Signal only | 10 s | 99.63% | 81.62% | 95.85% | 6/8 |
| Mixed | Guarded | 10 s | 99.52% | 82.49% | 95.94% | 7/8 |
| Mixed | Guarded | 20 s | 99.50% | 81.55% | 93.76% | 6/8 |
| Highway | Signal only | 10 s | 99.57% | 77.80% | 99.44% | 6/8 |
| Highway | Guarded | 10 s | 99.37% | 79.77% | 99.35% | 7/8 |
| Highway | Guarded | 20 s | 99.48% | 77.37% | 98.27% | 6/8 |
| Convoy | Signal only | 10 s | 98.63% | 67.12% | 94.97% | 4/8 |
| Convoy | Guarded | 10 s | 99.13% | 69.64% | 94.69% | 5/8 |
| Convoy | Guarded | 20 s | 98.44% | 69.38% | 92.52% | 4/8 |

At 10 s, guarded selection cut mixed rapid returns from 304 to 207, denials from 17 to one and collisions from 2,237 to 1,841. It returned 40 more receipts by three minutes but five fewer by close. Only 618 mixed DMs reached the recipient in ten seconds. For dispersed highway traffic, 533 arrived within ten seconds and the worst run confirmed 562/576 by close. A successful handoff could still take 590 s. A high eventual rate is insufficient for live tracking.

**Convoys.** Guarded selection reduced cap denials from 3,808 to 2,671 and gained 23 receipts. Raising the visitor limit to 24 removed those refusals but increased colliding requests from 9,238 to 13,420. Only 4,494/4,608 receipts returned and none of the eight runs reached 99%. Initial jitter of 0–40 s at the 16-seat limit reduced collisions to 8,722 but lost 27 receipts. Keep it disabled. These follow-ups reuse the additional seeds.

### Impact on other clients

The matched controls use the same three LR calendars and public visits. The visitor trials below use mixed traffic, 10 s IDs and guarded selection on the eight additional seeds.

| Metric | Residents only | With visitors |
|---|---:|---:|
| Resident DM receipts | 110,717/111,156 | 110,647/111,156 |
| Resident DMs delivered in 10 s | 51.23% | 50.99% |
| Receipts touching a converted site | 99.93% | 99.59% |
| Routine readings at sink | 98.30% | 98.22% |
| Alarms within 180 s | 3,072/3,072 | 3,072/3,072 |
| Group listeners reached in 60 s | 87.50% | 85.95% |
| Group listeners reached eventually | 99.34% | 99.38% |
| LR downlink slots occupied | 66.64% | 76.82% |

Peak visiting occupancy was 15, or 19 total out of 32. The busiest LR radio used 615.36 s of a modeled 1,800 s rolling hourly TX budget, including control and the feeder. The regional peak was 1,072.42 s. The 16-item source queues recorded 33 overflows against 28 in controls, including retries. Free TX budget cannot resolve simultaneous requests or occupied receive slots.

The dispersed highway trials delivered 3,071/3,072 alarms. The convoy case reached just **98.91%** of group listeners by expiry. Neither result supports a promise that roaming leaves other traffic unaffected.

## Client model and limits

The [client model](../../tools/loracell_capacity_ads.py) moves on a continuous route sampled each 10 s, including while admission is pending. Four visitors are silent, twelve are casual and eight are active. Every hour, sixteen of 48 six-turn conversations start in one five-minute interval. Subsequent replies depend on actual delivery. Randomly assigned talkers and quiet clients all move and seek service according to their own trip. No vehicle location feed is added to the DM load.

- Use the repository's [range curves](../../tools/qk_coverage.py), separate client-to-site offsets, common time-correlated shadow, 20% probability of 12 dB obstruction per client, 3 dB weaker uplink and independent packet draws. The second experiment also attenuates both directions across 450 m and 800 m road segments by 16 and 22 dB. These are synthetic propagation assumptions.
- Clients hear only successfully decoded IDs. Only one channel is listened to at a time. Moving clients monitor scheduled public visits. At a stop they spend three of four first positions looking for SR. The model assumes clients know the regional scan calendar. It does not measure first-ever discovery, actual battery draw, Doppler, adjacent-channel rejection or unsynchronized external interferers.
- The [calendar](../../tools/loracell_highway.py) leaves feeder appointments intact. Each converted cell reserves two open SF10 request positions and two scheduled contact positions per authorization frame, three data downlinks with returns, six shared data uplinks and profile-specific primary positions. Simultaneous open requests collide. Missed offers, full sites, expiry and retries consume time. Each handoff requires home approval. The current cell can continue to serve during authorization only when the radio path works and the handset is free.
- Early development runs omitted recovery turns after changing a site's role. The corrected calendar reserves a recovery map and three protected alarm opportunities. A second fix reclaims expired entries from the 64-ID duplicate cache and counts any live overflow. Only corrected runs appear in the tables.
- [Public mobility evidence](../loracell-mobility/mobility-evidence.md) motivates uneven traffic, missed discovery and common outages. It does not establish their local probabilities. Before relying on these numbers, log consented drives with attempt counts including misses, IDs heard per scan, pressure and age, handoff start and activation, time with no usable tower, packet direction, retries and returned receipts. Compare matched routes with different antenna placements and retain failed trips.

## Reproduce

The two CSVs hold every seed, denominator, control and stress variant. The code uses MIT and the original simulation data use CC BY 4.0. Credit Jonathan Yantis. Run from the repository root with Python 3.11.

```sh
python3.11 -B tools/loracell_mobile_sweep.py
python3.11 -B tools/loracell_mobile_sweep.py --rerun highway --root artifacts/local/new-drive --workers 8
python3.11 -B tools/loracell_mobile_sweep.py --rerun capacity-ads --root artifacts/local/new-drive --workers 8
python3.11 -B tools/loracell_mobile_sweep.py --root artifacts/local/new-drive
```

The [sweep](../../tools/loracell_mobile_sweep.py) lists development and additional seeds separately. `signal` ignores load, `load` applies the strong bias, `guard` protects the current cell, `steady` cuts retries early and `paced` adds initial jitter. `express` and `platoon` correspond to highway and convoy. Use `policy=empty` for matched controls. Pool counts before rounding. `starts` and `switched` refer to moves begun in the two scored hours. `bounce` counts returns within 120 s by activation time. `before_leg_end` excludes proofs received on a later lap or after a stop. Radio use, collisions and denials include the warm-up and drain hours.
