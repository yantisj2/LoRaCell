# Roaming bursts and moving GPS trackers

> Archived 10 s service study. See the [current mobile results](../../capacity/highway.md) and [archive notes](index.md).

**A 96-client burst produced the most activations in three minutes.**
The network completed 320 of 384 handoffs across four runs, averaging
0.444 activations/s. None finished in the first minute. For a short
overlap, the first-minute count matters more than the three-minute peak.

[Counts and tails](roaming.csv) · [Study driver](../../../tools/loracell_roaming_capacity.py) · [SF10 assumptions](../../loracell-sf10-roaming/findings.md)

For vehicles carrying messages, see [ordinary roaming under busy traffic](ordinary-drive.md).
[Fast local roaming](../../capacity/vehicles.md) remains an isolated experiment.

## Simultaneous handoffs with no application traffic

Twelve target sites each receive the same number of arrivals at the first
control boundary. Each burst starts with no backlog and zero overlap.
Counts pool four separate 180 s runs. The rate divides completed handoffs by
720 network seconds. The last counted switch occurs at 170 s. Pending moves
at the close count as failures. The 95th percentile includes successes only.

| Arrivals per run | By 60 s | Activated / offered | Failed | Activations/s | p95 wait |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 12 | 38 | 48 / 48 | 0 | 0.067 | 110 s |
| 24 | 70 | 94 / 96 | 2 | 0.131 | 120 s |
| 36 | 83 | 139 / 144 | 5 | 0.193 | 120 s |
| 48 | 67 | 185 / 192 | 7 | 0.257 | 130 s |
| 72 | 0 | 274 / 288 | 14 | 0.381 | 150 s |
| 96 | 0 | 320 / 384 | 64 | 0.444 | 170 s |
| 120 | 0 | 267 / 480 | 213 | 0.371 | 170 s |
| 192 | 0 | 39 / 768 | 729 | 0.054 | 170 s |

A target can assign one handoff opportunity per 10 s frame. Requests and
activation responses compete for those turns. Rotation gives other waiting
clients a chance before returning to an earlier request. At high load, that
leaves little time for the response or a retry. The highest tested first-minute
count was 83 at 36 arrivals per run. A continuously replenished queue could
behave differently.

## Does a moving vehicle deliver a fresh position?

Each baseline run starts with 24 attached vehicles, two per participating site.
Each produces 60 fixes in 30 minutes. A fresh fix reaches the serving site's
parent hub within 60 s of sampling. Each row includes **5,760 planned fixes**
and **96 vehicle runs**. A silent vehicle delivered no fix during its run.

| Speed | Activations / visits | Delivered | Fresh | Silent |
| ---: | ---: | ---: | ---: | ---: |
| Parked | — | 2,755 | 958 | 2 |
| 30 km/h | 1,339 / 1,435 | 1,684 | 602 | 4 |
| 60 km/h | 1,719 / 2,866 | 557 | 211 | 47 |
| 100 km/h | 660 / 4,773 | 62 | 23 | 85 |
| 130 km/h | 199 / 6,200 | 26 | 8 | 90 |

Moving rows require a cell change every kilometre with 100 m of dual
coverage. Even parked, only 16.6% of fixes arrived within a minute.
The tracker puts a 16-byte position proxy in the existing routine sensor
queue every 30 s. Ordinary primary appointments follow a 180 s calendar.
The four-entry FIFO discards the oldest reading when full. Six new fixes
can accumulate in one calendar cycle. A faster GPS sampling rate alone
cannot supply a reliable live track on this schedule.

**Overlap and cell spacing affect different deadlines.** At 60 km/h, 100 m
of overlap lasts 6 s. Extending it to 500 m gives 30 s. At 1 km spacing this
raised the count activated by the end of overlap from 0 to 828 of 2,866
visits and fresh fixes from 211 to 380. At 130 km/h, 500 m gives only 13.85 s,
shorter than the fastest 20 s activation observed. Extending mandatory
spacing to 3 km at that overlap allowed 1,727 of 2,064 visits to activate
before departure, yet only 448 of 5,760 fixes arrived within a minute.

**Weak clients can disappear from the track.** The weak subset starts
with less than 6 dB of minimum schedule or uplink margin. At 100 and
130 km/h with 1 km spacing and 100 m overlap, all 22 weak vehicle runs
were silent at each speed, losing all 1,320 fixes each time.

For each vehicle, take the longest elapsed time without a newer fix at any
serving hub, including the start and end of the run. At 30 km/h on the
1 km route with 100 m overlap the 95th percentile was 1,644 s, or 13.7 km
traveled. At 60 km/h it reached the full 1,800 s, or 30 km. Distance is
speed times elapsed time. Silent runs contribute the entire observation
window. Gaps may extend outside that window. These figures describe
movement during gaps, with no GPS error or onward map delivery modeled.

## Tune when to sample

At 30 km/h with changes every kilometre and 100 m of overlap, **timing a
fix for the assigned uplink** raised timely deliveries from 96 to 407 out
of 960 at the same low reporting rate. No extra appointments were added.

| Sampling and queue | Planned | Delivered | Fresh ≤60 s | p95 age on arrival |
| --- | ---: | ---: | ---: | ---: |
| Every 30 s, FIFO | 5,760 | 1,684 | 602 | 134 s |
| Every 30 s, latest only | 5,760 | 426 | 387 | 84 s |
| Once per 180 s cycle, random phase | 960 | 731 | 96 | 564 s |
| Once per 180 s cycle, assigned seat | 960 | 822 | 407 | 454 s |

The 30 s FIFO delivered the most fresh positions. Keeping just the newest
unsent sample reduced the age of delivered fixes but discarded history
that could have traveled in a batch. All replacements count as missing.
The slower schedule offered one sixth as many fixes. Aligning samples
helped at that rate, though late arrivals still had a long tail.

In the [driver](../../../tools/loracell_roaming_capacity.py), set
`latest_only=True` to replace a pending sample, or use `fix_s=180` with
`align=True` to sample at the start of the frame assigned to the last
activated seat known at the beginning of each 180 s cycle. A subsequent
move can change the seat. This still generates one fix per cycle, even
when access fails. The random comparison uses a fixed seeded phase per
vehicle. The [CSV](roaming.csv) includes the same comparisons parked and
at 60 km/h. Filter on `fix_s=30`, `queue=fifo` and `phase=random` for
the original tracker sweep.

## Scope and scoring

- The Python [operator model](../../../tools/loracell_operator.py) uses a
  healthy four-hub ring with two radios per hub and one at each of four
  towns and 16 home sites. Visitors rotate around four triplets of
  short-range sites. Idle residents retain their seats. The study disables
  DMs, multicast, alarms and ordinary resident sampling.
- The [fast admission policy](../../../tools/loracell_roam_proof.py) assumes
  prior roaming context and a known target schedule. Home still authorizes
  each binding. The fixed SF10 repeat can restore timing for one turn.
  Success requires the actual switch after activation. Discovery, cold
  joins and physical clock recovery remain outside this experiment.
  This model uses 10 s control frames throughout.
- Time between changes in seconds is 3.6 times spacing in metres divided
  by km/h. Overlap uses the same conversion. A seeded starting fraction
  staggers vehicles. Cumulative crossing times round up to a control boundary.
  The overlap clock starts there and prior service requires a whole frame
  inside it. A handoff turn itself blocks ordinary service. A visit starts
  only at a boundary before close. A switch must precede the next visit
  and run end. Every unfinished visit and undelivered fix counts against
  the corresponding total, including the final partial visit.
- The CSV pools seeds 81500 through 81503. The weak rows are subsets.
  `by60`, `by120` and `by_overlap` count switches by those deadlines.
  `age95_s` covers delivered fixes only. `pause95_s` and `pause95_m` use
  per-vehicle maxima. Percentiles use nearest rank. Empty fields indicate
  no eligible observation. Fix phases match across the baseline tracker cases. Scheduling
  changes can alter the sequence of loss draws.
- Vehicle speed changes the time available for handoff. The radio model
  retains each client's underlying link disadvantage across visits.
  It has no road map, speed-dependent fading or Doppler. These four seeds
  characterize this schedule and fixture only. No controller or radio was
  tested, and no universal speed limit follows.

## Reproduce offline

Run from the repository root with Python 3.11. The driver uses one process,
creates a new CSV and refuses to overwrite an existing one.

~~~sh
python3.11 -B tools/test_loracell_roaming_capacity.py
mkdir -p artifacts/local
trial=$(mktemp -d artifacts/local/roaming.XXXXXXXX)
python3.11 -B tools/loracell_roaming_capacity.py "$trial/roaming.csv"
cmp docs/archive/ten-second/roaming.csv "$trial/roaming.csv"
~~~

Study and code © 2026 Jonathan Yantis, MIT. Original simulated data © 2026
Jonathan Yantis, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
