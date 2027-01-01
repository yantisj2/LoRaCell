# Virtual clients and radio stress tests

[Simulator](../simulator.md) · [Diagnostics](diagnostics.md) · [Location sharing](location.md) · [Bluetooth hotspots](hotspot.md)

A single Nordic can supply the reception outcomes for many synthetic clients. The controller runs on the host. The client does not impersonate enrolled devices, handle their keys or send a join on their behalf. All participants on the same physical link share that link’s fades. A second recording changes the measured path. Putting recordings in sequence adds no simultaneous transmitters.

The [hotspot scheduler](hotspot.md#integration-notes) reuses the participant bitmap
to serve authenticated Bluetooth applications. Only occupied mailboxes
compete for a turn. The simulated identities in this exercise cannot grant
network access.

## Run an exercise

From the repository root with Python 3.11 and a C11 compiler, start with ideal input.

~~~sh
python3.11 -B tools/loracell_virtual.py --clients 100 --beats 120 --feeders 1 4 16
~~~

To replay authenticated field visits, use the same reviewed tower plan as the original captures. Give the directories in chronological order. Each directory needs its final tower.json. No keys, serial port, internet connection or physical radios are required for replay.

~~~sh
python3.11 -B tools/loracell_virtual.py --node solo --twin "$twin" --manifest "$manifest" \
  "$first" "$second"
~~~

For live observation, add `--follow 60` when the radio owner is recording two 59-report watches. Each has 60 busy beats including its final return beat. The observer reads radio.jsonl, emits provisional counters on stderr and waits for the final observations. A gap, changed prefix, failed completion, repeated session or mismatched twin prevents a final result. Capture files must be local and trusted. This tool never writes radio commands.

## Change the sequence

Pass a JSON file with `--events`. Times are zero-based busy beats. Training and gaps between watches are excluded. Events at the same beat execute in list order.

~~~json
[
  {"beat": 0, "op": "set", "first": 1, "count": 100, "target": 1},
  {"beat": 40, "op": "set", "first": 1, "count": 50, "target": 2},
  {"beat": 40, "op": "backhaul", "first": 0, "count": 30},
  {"beat": 60, "op": "fade", "first": 0, "count": 2},
  {"beat": 80, "op": "set", "first": 1, "count": 25, "target": 0},
  {"beat": 90, "op": "restart", "first": 0, "count": 1},
  {"beat": 96, "op": "set", "first": 1, "count": 25, "target": 3}
]
~~~

A set event names a consecutive range of aliases and their desired site. Site zero disconnects them. A different nonzero site starts a handoff. The old attachment remains valid until a paired uplink and return succeed. A new request supersedes an old one. A return after disconnection starts a new session. The queue discards replies for the previous session. The other events affect the entire exercise. Backhaul pauses the modeled egress, fade suppresses observed successes, and restart discards both queues with client bindings restored. The fixture does not time a real boot or perform cryptographic admission.

Each event occupies eight bytes in the offline plan. The default sequence is 56 bytes. The harness accepts at most 64 events. A future test image could preinstall the sequence and select it with a short authenticated run identifier, shared start beat and explicit expiry. It would need a separate test namespace, matched firmware, acknowledgement of the same scenario digest, and fail-silent handling of stale or conflicting commands. There is no remote shell or live event interpreter in the installed radios.

## Five-second service

For captures made with the [five-second calendar](diagnostics.md#five-second-diagnostic-calendar),
replay maps each physical turn by direction in time order. The first
half has seven uplinks and seven downlinks. The second has eight and
seven. A ten-second frame still funds at most three grant attempts and
four simulated backhaul parcels by default. The replay divides grants
2+1 and parcels 2+2. A second departure five seconds in can carry work
from the first half. Event times and expiry remain on the original
ten-second frame clock. Other captures keep a single departure.

## Interpret the counts

Each busy beat offers 15 client uplinks and 14 conditional returns for tower downlinks. A valid uplink and the next successful return stand in for an admission. Up to three such pairs per beat can go to pending requests. Other client turns serve active aliases round robin. A fade consumes turns. Missing RF packets create no arrivals. These counters cannot establish end-to-end delivery between independent clients.

Each arriving record enters the [compiled queue](../../tools/loracell_r2/controller.c). By default there are four simulated 216-byte parcel opportunities per beat on a separate ideal egress. The mix repeats three data and two sensor records in five, with every 37th marked urgent. Each record expires after 180 seconds. A forwarded primary data record gets one synthetic echo opportunity using a later tower downlink and its measured return. This is a test of correlation and queue pressure. No user DM receipt is inferred.

The feeder multiplier is the total offered records per successful upload. Only the first uses the original client path. Additional records model synchronized demand from other ingress links. They consume queue capacity without generating extra RF samples or extra echoes. The high multipliers deliberately exceed a single radio’s throughput. Interpret rejected records, expired entries, reset losses and still-queued records separately. The controller and the bounded echo queue each hold 192 entries.

The [C participant layer](../../tools/loracell_r2/virtual.h) takes caller-owned storage, with no heap, RF driver or wall clock. It needs eight bytes per alias plus two 32-bit bitmaps per 32 aliases and one pool descriptor. The arrays occupy 832 bytes for 100 aliases, 1,056 for 128 and 16,896 for 2,048. A session and sequence identify a send within the run and alias. Revision checks reject late grants. Counter exhaustion stops the exercise before an identifier can repeat.

© 2026 Jonathan Yantis. MIT.
