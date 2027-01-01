# How often can a vehicle change cells?

> Archived 10 s service study. See the [current mobile results](../../capacity/highway.md) and [archive notes](index.md).

With full home approval, **10 km/h** was the fastest tested speed at which
both pooled DM confirmation and handoff completion reached 99% on a route
requiring a change every kilometre. Only 13 of the 16 simulations passed
both targets at that speed. The weak-signal subset missed both.
Use the time between mandatory changes to plan a route. These results
do not establish a guaranteed speed.

For a route with overlapping long-range cells, see the [36 km corridor tests](highway.md).

[Per-speed counts and intervals](ordinary-drive.csv) ·
[192 trials](ordinary-runs.csv) · [Simulator](../../../tools/loracell_ordinary_drive.py)

## Results under busy mixed traffic

Each speed has 9,216 planned visitor DMs, including 2,952 involving weak
clients. The region offers about 7,212 DMs per hour including residents.
The last column counts runs where both all-visitor rates reached 99%.
Across the region, users can receive a message in one cell and return
the receipt from another. That is why receipts can exceed activations.

| Dwell (s) | km/h at 1 km | DM confirmed | Within 180 s | Activated | Weak DM | Weak activated | Both ≥99% |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 120 | 30 | 90.92% | 42.97% | 63.49% | 83.77% | 54.51% | 0/16 |
| 160 | 22.5 | 98.72% | 68.25% | 86.78% | 96.82% | 80.42% | 0/16 |
| 180 | 20 | 99.14% | 74.96% | 92.26% | 97.83% | 87.34% | 0/16 |
| 240 | 15 | 99.46% | 81.49% | 97.59% | 98.64% | 96.00% | 0/16 |
| 300 | 12 | 99.38% | 83.89% | 98.82% | 98.24% | 97.83% | 8/16 |
| 360 | 10 | 99.48% | 86.47% | 99.04% | 98.64% | 98.39% | 13/16 |
| 400 | 9 | 99.51% | 86.46% | 99.02% | 98.68% | 98.49% | 10/16 |
| 480 | 7.5 | 99.56% | 87.64% | 99.11% | 98.95% | 98.56% | 11/16 |
| 600 | 6 | 99.46% | 89.52% | 99.48% | 98.61% | 99.02% | 14/16 |
| 720 | 5 | 99.54% | 89.96% | 99.22% | 98.88% | 99.07% | 8/16 |
| 900 | 4 | 99.53% | 90.83% | 99.19% | 98.81% | 99.03% | 9/16 |
| 1200 | 3 | 99.56% | 91.06% | 99.67% | 98.98% | 99.39% | 13/16 |

**DM confirmation alone** exceeded 99% through 20 km/h and fell to
98.72% at 22.5 km/h. Handoffs fell below 99% at 12 km/h. At 10 km/h the
95% intervals were 98.85–99.88% for confirmation and 98.52–99.38% for
handoffs. Only the 3 km/h case cleared both thresholds at the lower end
of the pooled intervals. No speed cleared both in every run.

**Weak clients** never reached 99% confirmation on pooled counts.
Even at 3 km/h, 2,922 of 2,952 messages confirmed, one short of the
threshold. Seed 81504 contributed 22 of the 30 missing receipts at
that speed. Allowing more time does little for a persistently poor link.

The 10 km/h result represents 9,168/9,216 returned receipts and
15,212/15,360 completed visits. The handoff count had only **five
successes to spare** above the 99% threshold. At 20 km/h, 9,137/9,216
DMs confirmed eventually, but only 74.96% confirmed within three minutes
and 28,343/30,720 visits completed.

## Planning by time between changes

At constant speed, km/h = 3.6 × metres between mandatory moves ÷ dwell
in seconds. The spacing is how far a terminal can travel before it must
change its serving cell. A tracker can pass several small cells while
staying on a longer-range cell. This conversion holds link quality, timing,
load and overlap assumptions fixed. It cannot predict coverage.

| Time per serving cell | 1 km | 3 km | 5 km | 10 km |
|---|---:|---:|---:|---:|
| 3 min | 20 km/h | 60 km/h | 100 km/h | 200 km/h |
| 6 min | 10 km/h | 30 km/h | 50 km/h | 100 km/h |
| 8 min | 7.5 km/h | 22.5 km/h | 37.5 km/h | 75 km/h |
| 10 min | 6 km/h | 18 km/h | 30 km/h | 60 km/h |

The [previous SF10 speed study](../../loracell-sf10-roaming/findings.md#speed-and-cell-selection)
kept a shortened, home-authorized exchange. It cleared the two weak-client
thresholds at a 240 s dwell in pooled results. It used 48 seeds and did
not clear both thresholds at the lower end of its intervals. Do not use
its 15 km/h per kilometre result for the full exchange here.

## What these numbers measure

Every vehicle must switch, even when a radio link to the original site
might have remained usable. A visit passes when the client has decoded
activation before the next departure or the simulation ends. We keep
the last partial visit and every unfinished move. The old cell can serve
a whole control frame inside the overlap, capped at 12 s. A move can
finish after a service interruption.

The DM rate counts all six planned turns of each conversation, including
replies blocked by earlier loss. A receipt must reach the sender before
one hour from the conversation opener. The 180 s column also requires
the proof within three minutes of the individual turn. A later visit can
complete an earlier exchange. The two 99% tests apply separately to
their respective populations. They do not measure uninterrupted service.

- The four-hour [operator simulation](../../../tools/loracell_operator.py)
  uses a healthy ring with 24 sites and 28 radios. Twenty-four visitors
  rotate around four triplets of short-range cells under busy mixed traffic.
  The workload uses the `ten` demand level. DMs score conversations opened in the
  central two hours. Handoffs score the full drive. Offers are matched
  across speeds within a seed. The link draws can change with scheduling.
- The [benchmark](../../../tools/loracell_ordinary_drive.py) disables the
  one-round-trip authorization shortcut, the combined offer/proof turn
  and all experimental corridor privileges. Each change needs the home
  check, a separate challenge and proof, home commitment and activation.
  Retain pending receipt history, rotating turns and the existing
  [shared SF10 recovery](../../loracell-sf10-roaming/findings.md). The model
  assumes the target schedule is known and an SF10 repeat can restore
  timing for one turn. It does not include cold discovery.
- The five-second traffic calendar does not imply a five-second handoff.
  This mobility fixture still uses ten-second control frames. Speed
  changes time between required moves. The radio model does not simulate
  speed-dependent fading, Doppler, measured coverage or road geometry.
- Six original seeds, five additional seeds and five holdout seeds form a
  16-scenario sensitivity study. We retained the difficult seed 81504.
  The aggregate CSV includes 95% percentile intervals from 5,000 resamples
  of whole runs with replacement, grouping all clients and events from each
  simulation. They describe variability within this sample. They cannot
  establish radio reliability.
- A scheduled GPS fix has its own deadline. The [routine tracker test](roaming.md)
  delivered 958/5,760 readings within 60 s while parked. That schedule
  collects a sample every 30 s but assigns a primary upload every 180 s.
  None of its tested speeds attained 99% freshness.

### Reproduce

```sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/ordinary-drive.XXXXXXXX)
python3.11 -B tools/loracell_ordinary_drive.py "$out/ordinary-runs.csv" --workers 4
python3.11 -B tools/loracell_ordinary_drive.py "$out/ordinary-drive.csv" --report "$out/ordinary-runs.csv"
cmp docs/archive/ten-second/ordinary-runs.csv "$out/ordinary-runs.csv"
cmp docs/archive/ten-second/ordinary-drive.csv "$out/ordinary-drive.csv"
```

Keep [fast local reauthentication and passive forwarding](../../capacity/vehicles.md)
experimental. Their vehicle tests measure position delivery and local
attachment. They cannot substitute for endpoint DM confirmation.

Code and text © 2026 Jonathan Yantis, MIT. Simulated data © 2026
Jonathan Yantis, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
