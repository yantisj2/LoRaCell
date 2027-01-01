# LoRaCell 2G · Five-second service and optional ATAK

**Simulator profile.** The default offers an uplink and downlink to each outer site every five seconds. A single ten-second authorization frame covers both opportunities. Pending alarm parcels get an early retry. Keep ordinary traffic first and ATAK off unless the operator explicitly enables a profile. End-to-end delivery can take several turns.

[Operator datasheet](../../DATASHEET.md) · [Ad hoc networks](../../ADHOCNET.md) · [Simulator guide](../simulator.md)

## Choose a profile

| [Profile](../../configs/pilot) | Use and limits |
|---|---|
| [Municipal](../../configs/pilot/municipal.json) | Default. 24 sites and 28 service radios. Existing sensor cadence, ATAK off. |
| [Shared](../../configs/pilot/shared.json) | Two stationary crews of six and one desk. Tested at sites 8 and 12 on short, strong routes. Admission selects 0, 2 or 12 desk tracks once. |
| [Mobile](../../configs/pilot/mobile.json) | Six packs of eight clients. Each of three towers has one access and one feeder radio. Two fixed gateway radios need direct links to the desk. |
| [Mobile with three radios](../../configs/pilot/mobile-three.json) | Separate access radios per pack. All eight normal-loss runs exceeded the assumed site transmit budget. |

Schema 1 accepts integer `window_seconds` of 5 and `atak` of `off`, `shared` or `mobile`. Only mobile takes `radios_per_tower` (2 or 3) and `dispatch` (direct). Unknown, duplicate and incompatible settings fail validation. The files select offline experiments. They contain no device keys or radio programming commands.

## Current fixed-site default

The [selected queue](../beat-stress.md#selecting-a-fixed-5-s-queue) is `idle`. The scheduler serves its existing queues first. In an otherwise unused turn, it can repeat a pending group parcel after 5 seconds or a DM or receipt after 10 seconds. Sensor-only parcels get no extra copy. Source timers, priority order and the 10-second native ATAK retry stay unchanged. Mobile profiles use their own calendar.

Across the [60 matched primary cases](../beat-stress.md#fixed-network), the 5 s default returned 479,590 of 571,662 ordinary receipts within a minute, up from 457,985 at 10 s. By conversation close it returned 86 fewer receipts. Aggregate transmit time rose 1.29%. Regional reach at 60 seconds fell by more than one percentage point in 8 cases, even with ATAK off. Keep those regressions in the bench plan.

Enabling shared ATAK preserved the modeled ordinary counts in every pair under the assumed loss model. All 15,840 addressed receipts returned before expiry. Two runs missed the point deadline and six others missed 99% ordinary confirmation. The four additional overload runs all missed 99%. Reproduce the queue comparison with the [fixed replay script](../../tools/loracell_beat_replay.sh) using the `idle` rows in `balance/results`.

Use [the bench checklist](bench.md) to reproduce both passing and failing checks. In a fixed run, `ordinary_99_pass` tests the share of planned ordinary turns confirmed by close. For shared service, `measured_tests_pass` covers messages, tracking, points and coexistence. Require `joint_pass` to clear both sets of checks. Inspect the alarm and priority counts separately.

## Earlier pilot evidence

The fixed-site numbers below describe the original five-second queue before idle retries. The mobile trials are unchanged. Keep the two editions separate when comparing runs.

- **Mixed municipal.** Over 12 paired runs against the previous 28-radio schedule, the outer-route median fell from 24.4 to 20.0 seconds. The all-message 95th percentile rose from 159.8 to 166.5 seconds. Nine runs in each arm cleared 99% confirmation by close. Network transmit time rose 1.51% with five-second service alone and 4.22% with shared ATAK. Critical reports met 180 seconds in 4,605 of 4,608 cases. These are sums across radios.
- **Fixed crews.** Measure spare whole 48-byte records over 30 minutes after serving ordinary traffic. Decline a session below 12/min in any direction. Send two leaders to dispatch unless both uplinks reach 32/min, then send all twelve. Local fixes are offered every 15 seconds. Of 80 matched trials, 79 passed the measured ATAK and coexistence criteria and 70 also cleared 99% ordinary confirmation. Event ring seed 61359 reached only 66/72 point listeners in a minute. All routes admitted at least leaders. Mid-session readmission remains untested.
- **Mobile crews.** Two radios with direct dispatch passed service and planning limits in 16/16 trials. Receipts returned for 13,012/13,056 plans within a minute and 13,055 before 180 seconds. The third radio bought seven more early receipts for about 30% more aggregate TX. No shared municipal policy passed the full 48-client targets. Do not fall back silently to shared dispatch if a direct path fails.
- **Protection limits.** Fixed shared runs held the ordinary loss process constant. In the mobile sensitivity test, adding 5% loss to otherwise successful extended parcels broke the regional reach limit in 3/8 replays. Direct dispatch bypasses those queues. Physical coupling remains unknown.

See [fixed results](service.md), [fixed methods and gates](service-methods.md), [mobile handovers](mobile.md) and [mobile methods and gates](mobile-methods.md). Every planned turn counts, including blocked replies. Only receipts returned to the sender count. Ordinary conversations close one hour after opening. The native C++ companions process a scripted CoT subset with simulated RF. No Android client or hardware was involved.

## Run from the repository root

Use Python 3.11 with assertions enabled. Plain municipal runs use the standard library. Commissioning uses a host C compiler and Node.js 22. ATAK also needs C++17, pkg-config and development files for libxml2, SQLite and OpenSSL. Full checks use the project's requirements.txt.

```sh
make compare
make simulate
python3.11 -B tools/simulate.py pilot check --config configs/pilot/shared.json
python3.11 -B tools/simulate.py pilot run --config configs/pilot/shared.json --load municipal --graph ring --seed 61305
python3.11 -B tools/simulate.py pilot commission --config configs/pilot/mobile.json
python3.11 -B tools/simulate.py pilot run --config configs/pilot/mobile.json --scene stress --seed 61305
python3.11 -B tools/simulate.py pilot run --config configs/pilot/mobile-three.json --scene route --seed 61305
make check
make smoke
```

The JSON includes an offline marker. Runs write to fresh directories under `artifacts/local/`. Check the reported outcomes even when execution succeeds. `previous` is the matched control, `five_seconds` is the candidate alone and `shared` includes optional traffic. For mobile, `pass_all` checks TAK service and `budget_pass` independently checks peak site TX against 1,800 seconds per rolling hour. The ordinary baseline is separate. Use `--scene route` for normal loss and `stress` for higher loss. To compare the original 24/28-radio schedules use `python3.11 tools/simulate.py --plans range range4`.

## Discover and commission offline

One sponsor serves three logical tower claims over independent simulated paths with 5–9% and 9–11% directional loss. The installation window is 60 ten-second frames. Fixtures assume authorization, clock lock and storage readback. The host C join state machine replays confirmed logical assignments. The tool then checks a proposed expansion into six or nine tower radios. A single commission run also signs and verifies review images using ephemeral keys. The sweep assumes verified context. Missing reports block service, even if a device may have received a commit.

| [Tower case](data/commissioning/field.csv) | Ready per layout | Median / p95 |
|---|---:|---:|
| Normal | 128/128 | 130 / 190 s |
| 20 percentage points more loss | 128/128 | 210 / 350 s |
| West return path lost | 0/128 | — |
| West installation report lost | 0/128 | — |

Ready means three confirmed assignments. Loss of the west return path
caused a timeout. A missing installation report put the site on hold
for reconciliation.

Seeds 61305–61432 are paired across both layouts. The same logical join precedes each expansion. Installation times do not measure individual radio provisioning or live handovers. The commissioning fixture has one sponsor. The subsequent mobile traffic simulation uses two fixed gateways and consumes the pass/fail decision and radio count, without applying the review images.

**Discovery is a separate step.** In the [four-site beacon study](data/commissioning/beacons.csv), alternating two centers with period four, 255/256 listeners found some site in five minutes and 205/256 found their intended site. With the first center blocked those counts fell to 239 and 122. A single blocked center yielded zero discoveries. A hint alone cannot authorize a request. The invitation still needs an independent valid window. The beacon slot runs from 9.7 to 9.8 seconds. Timing checks cover the modeled schedules, with no concurrent hardware test.

The [four-board discovery study](data/commissioning/discovery.csv) completed 128/128 three-slot runs, p95 210 seconds. In [larger installations](data/commissioning/install.csv) the planned field flow completed 125/128 24-site town runs and 128/128 corridor runs. Successful p95 times were 2,660.8 and 5,600.8 seconds respectively. Inspect [placement failures](data/commissioning/placement.csv) before extrapolating.

```sh
python3.11 -B tools/simulate.py pilot study
out=$(mktemp -d artifacts/local/discovery-review.XXXXXXXX)
python3.11 -B tools/loracell_discovery.py "$out/discovery" --study 128
python3.11 -B tools/loracell_auto.py "$out/placement" --seeds 128
python3.11 -B tools/loracell_site_beacons.py --runs 256 > "$out/beacons.csv"
```

## Before any on-air pilot

1. Implement the versioned calendar and profile in device firmware. Bench-check the two service turns, beacon guard, clock loss, signed activation and rollback across mixed versions. Keep the previous known-good schedule available at every site.
2. Verify all radio identities, antenna isolation, timing and actual airtime with co-located radios. Exercise interrupted installs, persistent readback, deduplication, authorization and recovery. Reconcile missing reports before reassigning resources.
3. Verify Android ATAK interoperability, stale tracks, direct gateway failover and real sender receipts. Start with ATAK disabled and compare the same ordinary workload before and after admission.
4. Stop admitting ATAK if a direct path is unavailable, an extra alarm misses 180 seconds or ordinary early receipts, regional reach or timely readings drop by more than one percentage point. Revert the last coordinated change if ordinary service remains degraded. Recheck the 99% ordinary target, busy tails and failed point burst before broader use.

These are proposed operator checks. The simulator does not operate radios or implement automatic field rollback. See [verification limits](../loracell-simulator-verification.md).

## Evidence

Based on `b13bcbfaf640a0479f289dc98a7adb7c5a5493b3` and the local scheduling and discovery prerequisites imported in `d24e965`. The 569 service, 180 mobile and 24 municipal rows were regenerated from the earlier study outputs and checked against the saved tables. Commissioning, discovery, beacon and placement tables were generated during integration. CSV line endings are normalized to LF. [SHA256SUMS](SHA256SUMS) covers the twelve tables separately from the published manifests. Run `make check-evidence` to verify them. Full independent replays are described in the methods above.

© 2026 Jonathan Yantis. Original code and documentation MIT, original data CC BY 4.0. See [provenance](../../PROVENANCE.md).
