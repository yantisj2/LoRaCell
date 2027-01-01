# Private ATAK discovery with GNSS

An enrolled ATAK receiver can look for a local tower on its regular
ten-second timing carrier without waiting for a public site announcement.
This [offline reference model](../../tools/loracell_private_discovery.py)
omits the public announcement entirely. It changes no firmware, default
service, radio configuration or ATAK client. It adds no discovery packet,
public key broadcast or client transmission.

## Choose a search plan

Use private discovery for a managed network whose clients already have
a discovery key and a qualified GNSS clock. Public discovery remains
the default elsewhere. One radio at each site sends the existing QK
timing stream. Omit the public hint and its listening reservation on
every radio at the site. A passive listener can still detect RF.

**An unfamiliar site needs no entry in the client.** Give the receiver
a `Network` profile with a network-scoped discovery key, region, network,
trust generation and sequence count. Keep admission credentials separate.
Use a shared time origin, band plan and carrier profile. No tower list,
stored position, public announcement or initial probe is needed.
A stale fix or missing key suspends the search until both are valid. There is no public fallback.

- Prefer **two hopping sequences** where two sites can overlap. Use
  one only for isolated sites, four for denser coverage and eight only
  as needed. The protocol study allows 1, 2, 4 or 8. These are alternate
  sequences for one timing packet per site. They allocate no new RF slots.
- Each 32-frame block uses one keyed permutation of the 32 logical
  centers. For sequence `i`, rotate the center index by `i × 32 / count`
  modulo 32. Each site uses sequence `(site_id − 1) mod count`. Data
  scheduling retains its site-specific key and excludes the new timing
  centers. A private plan requires support at **both ends**.
- An unsynchronized receiver tries one sequence per ten-second frame,
  starting at the absolute frame modulo the count. After a first hit it
  follows that sequence for the next carrier. The authenticated source
  selects the site locally. No source can supply an access grant merely
  by being discovered.
- In overlapping coverage, give adjacent sites different sequences.
  Two synchronized sites using one sequence can collide indefinitely.
  The twin check rejects this case. Check each mutually audible area
  separately when reusing a sequence geographically.

For independent, existing per-site schedules the alternative
`Search(sites)` needs one to eight trusted candidates. The client scans
those in keyed order. This comparison does require a site list.

## Configure a manual twin

Under the existing router section on **every** board in the network,
add one line. This example uses the network in the two-site `mixed` plan.

~~~text
router loracell 5/34
  discovery private-gnss lanes 2
~~~

The [review compiler](digital-twin.md) adds two bytes per board. No key
enters the text or binary config. With the command set, the simulated
public beacon builder returns no packet, including pressure and join
offers. Signed admission policy still applies. Removing the line from
all boards restores the default. A partial change, a mismatched count or
an overlapping timing sequence fails plan validation. A shutdown keeps
its sequence reserved. Each site uses one timing source. The manual
planner treats all configured access sites as mutually audible.

This option covers the offline twin and binary review path. The radio
test firmware does not install it. Use a separate synthetic topology for
public issue reports. The sharing tool rejects private discovery plans.

## Receive and validate

1. Feed a new `Search(network)` or `Search(sites)` a local `Fix` through `plan`. Supply UTC
   microseconds, associated PPS validity, age and an uncertainty bound.
   This model requires age under one second and uncertainty at most
   500 µs. PPS without the associated second is insufficient. Resolve UTC
   discontinuities before resuming.
2. Tune one receiver to the returned `Listen` appointment. Its center is
   a logical [regional index](../qk-regions.md#dwell-and-rf-accounting).
   Use the existing 18-frame QK cycle at BW500, with SF8 4/7 for 108 bytes
   at frame 0, SF8 4/6 for 76 bytes at frame 9 and SF7 4/6 for 76 bytes
   otherwise. Reserve 30 ms to tune, the full −200 to +250 ms launch
   range, 500 µs on either side and the frame's airtime.
3. Call `observe` once at the scheduled close with fresh GNSS, actual
   center, captured launch estimate and carrier evidence. Pass no packet
   on a miss. The first valid observation selects a candidate locally.
   The next frame must authenticate the previous captured tag under the
   same boot before the model marks a match. This conservative subset
   uses only the immediately preceding frame. A miss rotates the search.
   A complete sweep without a hit tries every sequence once.
4. Before planning the next frame, `admission_candidate` can pass the
   site identity to a separate controller. Supply a current verified
   [join window](../../tools/loracell_site_beacons.py), matching boot and
   generation, and a known timing error bound of at most 5 µs. Both
   five-second service windows share one authorization frame. A match
   supplies **no permission to transmit**.

The admission controller still has to verify tower authority, source,
stream, META, plan, access position, cell, invitation, contention rules
and timing through packet end, including propagation and drift. Require
fresh device authentication, lease and grant before user traffic, then
apply the [ATAK load checks](../five-second/README.md). Discard old
state and restart on a trust, serving or clock context change. No
holdover credit is given here. See the [timing rules](../qk-cell.md#trust-time-and-channel-hopping).

The model uses standard-library HMAC-SHA256 with separate labels for
scan order, control hopping and synthetic carrier evidence. The latter
models an authenticated capture and delayed report. It assumes a source
selector is recoverable from the timing stream, and binds it to the
evidence. This assumption needs wire-level verification before any
firmware change. No added identifier or MAC bytes are charged in the
study. A real receiver needs a timing verifier and qualified capture
hardware. Shared-key holders could generate the fixture evidence.
Removing a public hint does not conceal periodic RF, authenticate a
tower uniquely, prevent interference or protect against false GNSS.

## Reproduce the search comparison

From the repository root run

~~~sh
python3.11 -B tools/test_loracell_private_discovery.py
python3.11 -B tools/loracell_private_discovery.py
~~~

To check a local [digital twin](digital-twin.md) without supplying
secrets or modifying the desired state, run the following with a
single-network plan. Omit `--lanes` for an already configured private
twin. On a public twin the flag requests a temporary simulation.
The study uses a public fixture key, treats
enabled access sites as mutually audible and adds no outside sites.
It skips disabled interfaces and groups access radios by site. Expand
presets to explicit cells first.

~~~sh
python3.11 -B tools/loracell_private_discovery.py --twin "$twin" --lanes 2
~~~

There are 1,024 starts per row, seeds 61305–62328, with a 30-minute
timeout. Private rows stop at the authenticated delayed match. The
[public comparison](../loracell-site-beacons.md) stops earlier in the
join process, at the target's unauthenticated hint on a fixed center
with 100-second windows. Neither endpoint counts successful admission.

| Search | ≤60 s | ≤300 s | ≤1,800 s | Median | p95 | Mean radio time |
|---|---:|---:|---:|---:|---:|---:|
| Network, 1 sequence, 1 site | 985 | 1,024 | 1,024 | 18.86 s | 56.16 s | 1.538 s |
| Network, 2 sequences, 1 site | 885 | 1,024 | 1,024 | 26.13 s | 91.07 s | 2.134 s |
| Network, 2 sequences, 2 sites | 1,012 | 1,024 | 1,024 | 17.64 s | 46.48 s | 1.397 s |
| Network, 4 sequences, 1 site | 654 | 1,024 | 1,024 | 43.33 s | 141.04 s | 3.236 s |
| Network, 4 sequences, 2 sites | 911 | 1,024 | 1,024 | 28.23 s | 82.71 s | 2.057 s |
| Network, 4 sequences, 4 sites | 1,016 | 1,024 | 1,024 | 16.96 s | 39.39 s | 1.289 s |
| Network, 8 sequences, 1 site | 331 | 975 | 1,024 | 84.39 s | 296.45 s | 6.206 s |
| Network, 4 sequences, 2 on same sequence | 0 | 0 | 0 | >1,800 s | >1,800 s | 95.067 s |
| Public target hint | 54 | 278 | 893 | 649.21 s | >1,800 s | 787.822 s |
| Site list, 1 candidate | 979 | 1,024 | 1,024 | 18.29 s | 56.81 s | 1.505 s |
| Site list, 4 candidates | 675 | 1,020 | 1,024 | 41.32 s | 158.33 s | 3.289 s |
| Site list, 8 candidates | 402 | 981 | 1,024 | 71.26 s | 266.83 s | 5.406 s |

The network rows accept any of the indicated local sites. Unrelated
interferers fill out the four audible transmitters. Public and list rows
have one target and three competing sites. Extra listed candidates are
out of range. All private trials assume a fresh GNSS fix at startup,
simultaneous +80 ms launches, loss on any co-channel collision and no
capture. Both arms share random start times, 5% common outage and 10%
receiver loss draws per frame. Public search listens continuously.
Private cost sums complete appointments, including misses. Timeouts
count in the means and rank after successes. The script also reports
first hits. GNSS startup and energy, drift, adjacent interference, CPU,
sleep transitions, grants and admission exchanges are excluded.
Radio seconds are a listening budget. No current or battery life was measured.

## Tower cost and limits

The four-site public comparison reserves 3.6 s/h per participating radio,
including about 0.250 s/h of beacon RF per tower. Omitting those visits
also removes public inventory and neighbor discovery. Existing QK costs
17.024 s/h per tower in either case. Additional private discovery RF is
zero. No extra service capacity is assumed.

Each tower reuses [Schedule](../../tools/qk_dwell.py) for a full
32-center permutation per 32 frames, including skipped opportunities.
Its other positions exclude the same and adjacent frames' timing centers.
The longest carrier is 112.768 ms. Under the [beat calendar](../qk-beats.md)
the gap from +9.576592 s to the earliest reuse two frames later is
10.223408 s. Keep every burst including reserve within 400 ms per
transmitter per center in any sliding ten seconds. The tests check the
schedule and carrier bounds. They do not replay combined traffic, prove
regulatory compliance or establish hardware readiness.
