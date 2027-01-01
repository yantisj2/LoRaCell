# Methods and replay

Local study at LoRaCell revision `b13bcbfaf640a0479f289dc98a7adb7c5a5493b3`. The source overlay uses the previous service calendar, native endpoint and 48-client pack studies. Original code and documentation are MIT. Generated data are CC BY 4.0, Jonathan Yantis, 2026. See [provenance](../../PROVENANCE.md), [simulator guide](../simulator.md) and [verification limits](../loracell-simulator-verification.md).

Use the integrated sources in this branch. Use Python 3.11, C++17, pkg-config, libxml2, SQLite and OpenSSL development libraries. From the root run the following.

```sh
shasum -a 256 -c docs/five-second/SHA256SUMS
python3.11 -B -m unittest discover -s tools -p 'test_loracell_moving.py'
WORKERS=6 sh tools/loracell_moving_replay.sh
```

The script creates a new directory. It retains the seeds, relative paths and assertion checks. Use tools/loracell_moving_report.py with the parent run directory to rebuild aggregate tables. The tables exclude native builds, temporary databases, keys, logs and preliminary tests.

## Matrix and placement

Seeds 61305, 61319, 61330, 61342, 61343, 61353, 61356 and 61359. Five forwarding policies × two mobile radio layouts × two loss profiles × eight seeds give 160 primary trials. Another 16 keep original pack assignments with gateway crossings on the first four seeds under higher loss for adaptive and direct service. Four controls suppress all endpoint receipts on seed 61305 with normal loss and both paths and layouts. All four produced zero confirmations. Each layout uses the same offered-message, route and municipal slot fingerprints for its matched comparisons. A changed assignment can change the phase of position offers. This is an engineering comparison with reused seeds.

The municipal ring has 24 sites and 28 service radios, with two radios at hubs 0–3, one at each of four towns and sixteen outer sites. Use the five-second outer calendar, early alarm custody retry, stable repair order and ten-second authorization. Each fixed gateway at outer sites 8 and 12 has one additional radio for the mobile service. Both municipal links lead to hub 0. The 48 field handsets, six or nine mobile radios and two fixed gateway radios are extra. A third radio splits the 16 clients at each tower into two independent access groups of eight. The dedicated feeder stays the same. Direct service assumes the gateways can reach the same desk without another radio hop. Shared service sends through the two ordinary municipal links in both directions. A decoded leader update is sent once per required return gateway and then fanned out to other towers.

The 416 regular residents generate dynamic plus traffic. An extra 832 registered sensor sources, 52 at every outer site, produce readings only from minute 30 through minute 90. During quiet periods the harness cancels only the new sample before transmission and retains older readings. Per-phase assertions verify 4,160, 12,480, 12,480 and 4,160 offers per half-hour. Sensor denominators use actual scheduled offers instead of assuming every registered source reports all day.

## Timing, traffic and movement

The municipal simulation runs four hours and scores the middle two. Mobile service runs for the same two scored hours with ten minutes at either end. Each five-second pass provides a grant, three message and three position opportunities per eight-person pack and ten two-record downlinks per access radio at SF9. At SF7 the half-duplex feeder has four 216-byte turns per direction per tower. The calendar uses 30 ms guards, 35 ms local staging, 300 ms dispatch staging and 108.576 ms spare time after its end reserve. It assumes separate logical lanes and shared gateway custody state across handovers.

Every field client and desk uses an independent native C++ LC companion with synthetic keys and SQLite state. Scripted CoT XML is encoded into authenticated 48-byte records and checked after reconstruction. The Python simulator supplies motion, schedules and losses. Per run there are 25,920 positions, 816 addressed plans including blocked replies, 36 points with eight viewers each and 624 directed track/viewer pairs. Each pack has one leader on alternating five- and ten-second gaps and seven other users at 15 seconds. Six leaders are shared globally. The desk target includes all 48 even in reduced modes. The separate essential minimum excludes only the 42 nonleader desk pairs.

Three towers cross a two-kilometre corridor on staggered 40-minute returns. Gateway switches interrupt the feeder for 10 seconds normally and 30 under higher loss. At longitudinal crossings of neighboring towers, two packs exchange assignments. A transferred pack misses local access for 5 or 15 seconds respectively. These are scripted reassignments with at most 200 m lateral separation and equal occupancy. Coordinates can jump at reassignment. The model assumes roster updates and shared authorization. It does not implement individual roaming signaling. Each trial has 18 gateway changes affecting 36 leaders and 12 pair exchanges affecting 24 leaders. Handover delay counts the first received fix born at or after that event for each affected leader. It includes beacon timing and downstream backlog. All delays use planned denominators, even when a fix never arrives.

## Capacity, protection and scores

Ordinary service runs first. The replay records the actual packet size, timing and loss draw of each gateway turn. Extra records use a four-byte suffix header or a 24-byte envelope on idle turns. Occupied packets share the original loss outcome. Empty turns use independent seeded losses. Reserved ordinary bytes and deadlines cannot be displaced. The 64-record gateway queues coalesce positions. The original small-crew admission threshold cannot fit all 48 clients. This test deliberately keeps all six packs active to expose overload.

- Fixed forwarding repeats each record once when possible and uses queue age for tracks.
- Adaptive prioritizes messages, removes blind fix repeats and favors a due leader before the least recently forwarded source. It looks back over up to 24 prior turns per direction. At ≥24, ≥12 or fewer spare records per minute per attached tower, leaders become due after 10, 15 or 30 seconds respectively. These intervals are priorities, not guaranteed delivery rates.
- Leaders only removes other desk positions and trims repeats for chat and points. Emergency priority switches to leaders below 32 spare records per minute per attached tower, can evict queued positions for messages and promotes HELP and CANCEL over other traffic. Those thresholds and the scripted handover gaps are assumptions for this study.
- Direct uses the same mobile access, field feeder, timing and mobility without the municipal capacity limit.

Eight municipal baselines plus sixteen replays give 24 city runs. Replays use the first four seeds and actual adaptive higher-loss transmissions from both radio layouts. Clean replay verifies the identical ordinary histograms and full incremental TX. The independent 5% loss sensitivity replays the offered extra sizes into available room as ordinary retries change. It does not feed those additional losses back into the mobile simulation. Coexistence requires no additional alarms missed by 180 seconds and at most a one-point loss each for ordinary proof and regional listener reach by 60 seconds and readings strictly under 180 seconds. Ordinary conversations close one hour after opening.

A mobile pass requires ≥95% sender receipts by 60 seconds and ≥99% before 180 seconds, ≥95% time fresh at 60 seconds on every track and ≥99% pooled time below 120 seconds, ≥95% point recipients by 60 seconds and ≥90% complete points by expiry. Only a returned endpoint receipt counts. The separate site budget uses peak rolling 720-pass TX. Total mobile TX sums all additional radio transmit times over 8,400 seconds scaled to one hour. It includes municipal packet extensions. Receive energy and timing radios are excluded.

No Android application, human response, measured RF, adjacent-channel coupling, real physical handoff, hardware timing or legacy mesh interoperability was tested. Synthetic losses and the 1,800 s/h planning limit are not regulatory findings. The prior selective channel reuse and mixed gateway ticket issues remain open.
