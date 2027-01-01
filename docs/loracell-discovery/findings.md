# Adding two buildings and two towers

[Operator configs](../loracell-core/configuration.md) · [Digital twin](../loracell-core/digital-twin.md) · [Larger networks](medium.md) · [Discovery simulator](../../tools/loracell_discovery.py)

Start with one managed tower and open a timed installation window for known boards. A new board listens for local offers, proves that it is authorized for this installation, and waits for an assignment. The network chooses its parent, site, cell and radio positions. Existing users keep their IDs. No operator has to edit a neighbor list on a rooftop.

~~~text
Existing MeshCore channel
          |
     Ridge gateway ── local Wi-Fi ── Ridge access + directory ── Wi-Fi standby
                                            │
                          ┌─────────────────┼─────────────────┐
                     Hall · SR         Office · SR         East · MR
                                                               │
                                                           Park · MR
~~~

This [starting twin](ridge.json) combines three approved revision 1 boards. The example uses six radios including the fixed-channel MeshCore gateway, plus one Wi-Fi-only standby. The directory pair shares a failure site. Each LoRaCell radio requires local PPS, including a building radio. The model assumes a working reference and compatible spectrum plan before admission. No time distribution, WAN or phone is assumed.

**The two buildings serve LoRaCell clients.** The explicitly configured Ridge gateway imports one MeshCore channel into group 40 and retains one previously approved DM contact binding. The gateway test accepts one import, rejects a duplicate and prevents an echo. It does not demonstrate over-the-air group delivery. Remove the gateway from the starting twin to leave all legacy services off.

## What changes

The [approved additions](expansion.json) contain IDs and roles only. Device-specific credentials and operator approvals exist independently. The [synthetic RF paths](paths.json) supply loss probabilities to the experiment. They are invisible to the allocator. The first number is loss from the prospective parent, the second from the joining board. A missing edge cannot carry a frame.

In the staged run with seed 61305, the allocator produced the following assignments. Other orders may allocate different positions.

| Site | Node | Cell | Access position | Parent | Backhaul position |
|---|---:|---:|---:|---|---:|
| Ridge | 101 | 1 | 1 | Local authority | — |
| Hall | 301 | 2 | 2 | Ridge | 1 |
| Office | 201 | 3 | 3 | Ridge | 2 |
| East | 401 | 4 | 4 | Ridge | 3 |
| Park | 501 | 5 | 5 | East | 4 |

Only the parent and new node change at each step. For Office this is the generated interface.

~~~text
interface lora0
  access cell 3 profile sr channel-slot 3
  backhaul neighbor 101 channel-slot 2 pairs 1
  no shutdown
~~~

Ridge acquires the reciprocal line. East can later sponsor Park. A building cannot authorize more towers. The example generates full revision 1 startup files, JSON snapshots, simulated observations and development images. Generating a review catalog does not authorize its installation.

## How discovery works

1. The operator opens a ten-minute campaign. The designated authority and eligible direct MR children rotate signed offers. An offer alone cannot establish membership. Use device-specific trust, an approved role and a fresh response bound to the selected context. Changing contexts requires fresh admission.
2. An applicant hearing a valid offer picks one of three request positions, then waits one to three beats before retrying. Simultaneous requests in one position collide. The parent forwards at most one successful request. The first usable two-way path wins. This does not optimize long-term signal quality.
3. One writer reserves the next free link and checks both endpoints in a copy of the twin. No directory change, new gateway permission, transit right or peer agreement is implicit. The two files must each fit a single 176-byte image fragment. The parent receives its update locally or over the existing link. Forward each remaining transfer over every required hop.
4. Wait for both staged replies before activation. Retry idempotently. Allow twelve beats for staging and a separate twelve for activation, bounded by the campaign. Before activation a timed-out candidate can expire. Once the outcome is uncertain, stop assigning links and obtain authenticated installed-state reports. Keep the last confirmed view and the uncertain candidate separately. No election or automatic reclamation on silence.
5. Close the window on completion or timeout. Regular operating traffic and restart recovery are outside this experiment. The small profile stops at four links, three neighbors per board or two hops. These are choices for this profile. [The medium study](medium.md) tests a different calendar.

## Results

[Summary](summary.csv) · [Individual runs](trials.csv) · 512 paired seeds, 61305–61816. Completion requires an installed-state reply for every requested site within its window. Times are rounded to beats. Median and p95 condition on completion. RF seconds sum every transmitter, including collided requests. Reserved time includes empty listening opportunities.

| Campaign | Complete within 10 min | Within 3 min | Median / p95 | Mean RF seconds |
|---|---:|---:|---:|---:|
| Four boards, one request position | 512/512 | 197 | 190 / 260 s | 7.85 |
| Four boards, three positions | 512/512 | 435 | 160 / 210 s | 6.84 |
| Two buildings first | 512/512 | 512 | 70 / 110 s | 2.39 |
| Two towers in a second window | 512/512 | 512 | 80 / 110 s | 3.77 |
| Higher loss, one shared retry deadline | 482/512 | 54 | 240 / 360 s | 9.53 |
| Higher loss, separate activation deadline | 511/512 | 54 | 240 / 370 s | 9.67 |

The two staged rows cover separate windows. Their times exclude the interval between visits. The high-loss test adds 15 percentage points to each independent directional erasure probability. The unresolved run was seed 61474. When Park could hear East but never reply, all other sites joined and Park stayed out in every trial. Losing all Park installation reports stopped every campaign for reconciliation. A fifth request after four confirmed links consumed zero discovery frames in the reference runs.

Each 10-second beat reserves either discovery, staging or activation time. The assumed 112-byte offer and up to three 48-byte requests occupy separate 400 ms intervals. Three requests with 30 ms guards fit within one interval. A relayed request needs another interval. Staging takes up to six intervals and activation four. A nominal 31-center profile excludes the legacy carrier and checks 24 positions including crossover and prior occupancy. This is an alternate coordinated calendar. The schedule needs separate validation with real access traffic, neighboring networks, radio isolation and applicable spectrum rules. Authentication, PPS readiness and durable writes are modeled state transitions. Secret handling, field interference, signing latency, persistent recovery and an executing radio controller are untested.

## When users keep MeshCore handsets

A native SR tower alone cannot receive a legacy handset. A separate [tunnel experiment](../../tools/loracell_buildings.py) adds a fixed-channel radio on tower Wi-Fi inside each isolated building. The operator explicitly selects legacy tunnel service at Ridge instead of translating that route. Keep the old RF path and the tunnel from exporting each other's copies. No new bridge is started by discovery.

[Per-seed results](tunnels.csv) use the existing [best-effort tunnel model](../loracell-compat.md) after commissioning, with the two discovered direct links, 24 legacy users at Ridge and eight in each building. The workload supplies six DMs, one group post and three control frames per user per hour. Sixteen paired runs each score the middle two of four hours. There is one client attempt and no tunnel retry. The radio pairs are reserved solely for this test. Native load, uncontrolled legacy overlap, real device timers and cutover are excluded.

| Pairs per link per beat | Remote DMs delivered ≤60 s | Sender receipt ≤60 s | Receipt before estimated first timer | Remote group listener reach ≤10 s / ≤60 s |
|---|---:|---:|---:|---:|
| 1 | 3,170/3,860 | 2,586/3,860 | 0/3,860 | 67.75% / 80.86% |
| 2 | 3,147/3,860 | 2,557/3,860 | 118/3,860 | 81.74% / 82.46% |

Group results count 7,168 listener-post opportunities per plan. The additional turn helps early group delivery. Ordinary legacy DMs should keep their existing working route. These numbers do not establish compatibility or an acceptable service guarantee.

## Run locally

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/discovery.XXXXXXXX)
python3.11 -B tools/loracell_discovery.py "$out/staged" --case staged
python3.11 -B tools/loracell_discovery.py "$out/incomplete" --case no-report
python3.11 -B tools/loracell_discovery.py "$out/study" --study 512
python3.11 -B tools/loracell_buildings.py "$out/tunnels.csv"
python3.11 -B tools/test_loracell_discovery.py
~~~

Use Python 3.11 and Node.js. With `--case three`, use `--base`, `--claims` and `--paths` for another small installation. Review `observed.json`, the `.plan` and `.cfg` files. On an uncertain activation, compare `quarantine.json` with the confirmed plan. Do not use the temporary development key on a device.

© 2026 Jonathan Yantis. Text and code MIT. Original tables CC BY 4.0.
