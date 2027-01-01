# Link diagnostics and digital twin replay

[Bench procedure](../two-node-test.md) · [Measurements](../two-node-results.md#on-air-client-diagnostics) · [CLI](../../firmware/pair/diagnostics.py) · [Management design](in-band-review.md)

Use a snapshot to check the next complete interval. Use a watch to follow the next minute of traffic. Each regular report covers a completed 10-second interval. The [five-second calendar](#five-second-diagnostic-calendar) also returns two partial snapshots per interval. The tower can replay a report without a client USB log. The optional audit uses both logs to check what the tower inferred.

The [field visit](#authenticated-field-visit) uses an HTV4 and a battery-powered T096. Use the 16-byte summary for link counters or explicitly select the 50-byte extended reading for packet maps and timing. A controller is optional. No background reporting, configuration activation or automatic retuning takes place.

Replay multiple [virtual clients](virtual-clients.md) from completed or growing captures. The [location study](location.md) uses synthetic fixes. The [W12 observer](../w12-tower.md) can listen to these turns without acquiring a client credential.

Plan a [short sequence of trials](lab-recipes.md), check a [field scorecard](field-gate.md) and [share a sanitized replay](sharing.md).

## Try a watch offline

From the repository root, use Python 3.11, a C11 compiler and Node.js for the review image compiler. The following commands create fresh files under ignored local storage. They never open a serial port.

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/diagnostics.XXXXXXXX)
python3.11 -B tools/loracell_config_binary.py "$out/config"
twins="$out/config/twins"
diag() {
  python3.11 -B firmware/pair/diagnostics.py "$@" \
    --twin "$twins/solo.json" --node solo --manifest "$out/config/manifest.json"
}
diag snapshot "$out/start" --virtual --field
diag watch "$out/run" --virtual --field --extended
diag watch "$out/five" --virtual --field --extended --calendar five --reports 59
diag watch "$out/sr" --virtual --field --extended --calendar sr --reports 59
diag compare "$out/run" --reference "$out/start"
diag inspect "$out/run"
diag trace "$out/run"
diag verify "$out/run"
diag replay "$out/run" --json
diag plan "$out/run" --from-site 24 --clients 1 \
  --scenario "$twins/ring24.json" --scenario "$twins/line24.json" \
  --scenario "$twins/star24.json"
~~~

Omit `--field` for the original QK9 bench without authenticated activation. QK9 always uses the extended record. Run `python3.11 -B firmware/pair/test.py` to exercise both schedulers, including missing requests and a lost timing carrier. The two virtual field schedulers exchange real encoded frame bytes through a local socket. The older QK9 fixture uses a temporary file. Their artificial delays always require a timing recheck.

| Command | Evidence and scope |
|---|---|
| `snapshot`, `watch` | Create a new private run folder. A watch requests six reports once. No repeated polling. |
| `inspect` | Latest requested interval and session totals. Age uses the host's receipt timestamp. A missing last interval stays missing. |
| `trace` | Join downlink and receipt-sent bitmaps to tower positions, SF, centers and raw IRQ values. A missing uplink receipt may be identifiable only as a count. |
| `replay` | Recompute the observations from `tower.json` alone. No hardware, private adapter, client log or client PPS needed. |
| `compare` | Compare signal samples and delivery counts across two captures of the same plan and protocol. |
| `verify` | Separately reconcile the radio bytes, counters, bitmaps and five timing samples against `witness.jsonl`. Include incomplete coverage and trigger exceptions. |
| `plan` | Price new traffic for the observed session length and compare optional regional routes. This calculation has no write authority. |

## Five-second diagnostic calendar

Select `--calendar five` on a matching HTV4 and T096 build. The timing
pilot and authorization still cover ten seconds. Each half carries a
client snapshot 2.376 s in and a tower response 4.080 s in. Those are
scheduled start offsets. The client echoes the response on its next
snapshot. A complete 60-frame watch has 120 snapshots, 119 possible
returns and 59 reports covering complete frames. The last snapshot
has no later return window. It stays in the link totals.

The two SF9 positions 22 and 27 exchange directions. Positions 7 and
22 carry a 16-byte running link summary. Positions 12 and 27 return
the latest observed window. The authenticated body replaces padding
with a type, window index and two echo indices. The value 255 means no
observation. Frame lengths, centers, guards and conditional 16-byte
receipts stay unchanged. Each full report still uses position 1 of
the next frame. Snapshot counters start over at the ten-second boundary.

The tower emits an `F` observation only after an authenticated uplink.
`five_seconds.next_window` counts complete exchanges returned in the
very next snapshot. `round_trips` also credits later returns once.
Missing observations remain in the scheduled denominator. A short
link receipt alone does not prove a complete exchange. A passive W12
uses the base receive map because the PHY and start times match. Its
CRC and clear-header observations never contribute to these counts.

This exercises a single radio pair under load. Regional forwarding,
admission and group delivery still need separate service trials.

### SR, LR and MR PHY trials

On matching HTV4 and T096 builds, select `--field --calendar sr` for
short range. After a watch ends and the cooldown expires, a fresh
authenticated activation can select `lr` or `mr` within the same local
visit. The twin and its access profile stay unchanged. Selecting a tower
with an SR binding alone leaves the bench waveform unchanged. Use
`--calendar five` for the original mixed control.

| Calendar | Range SF | Mixed SF | Short SF | Maximum scheduled RF per 10 s beat |
| --- | ---: | ---: | ---: | ---: |
| `sr` | 8 | 7 | 5 | 1.869408 s |
| `lr` | 10 | 9 | 8 | 4.918912 s |
| `mr` | 9 | 8 | 7 | 2.961920 s |

These fixed trials use [the active model’s spreading factors](../../tools/loracell_active.py)
at BW500. Each busy beat keeps the timing pilot and five-second directions.
Positions 1, 7, 12, 22 and 27 use SF8 for reports and echoes. In each
remaining turn, the offset selects a 40-byte range probe at +680 ms,
a 40-byte mixed probe at +376 ms or a 64-byte short probe at +80 ms.
That gives 10 range, 7 mixed and 7 short probes per beat. Each has a
conditional 16-byte receipt at the same SF. Shorter frames bound LR
airtime. Keeping lengths identical across profiles permits matched trials.
The table includes all conditional returns. None of these calendars reaches
50% scheduled RF. They exercise neither adaptive grants nor service
traffic. A clean trial cannot qualify 50% load, range or clock accuracy.

Replay reports the selected `phy_trial` separately from the binding.
Extended reports include `timing.receipt_intervals` at positions 4, 6,
13, 19 and 29 when both ends have the exchange. Each interval runs
from data TxDone to receipt RxDone on the sender’s counter and includes
turnaround and receipt airtime. The tower runs at nominal 80 MHz and
the client at 16 MHz. Missing samples stay absent. Timing stays at
`RECHECK` until an independent calibration covers the trial. Summary
reports have no timing samples.

QKA uses option 19, 35 or 51 for SR, MR or LR plus the existing stop
bit. In the authenticated activation, calendar 3 with size bit 3 set
requires selector 5, 6 or 7 at byte 67. Older builds reject the option
or report size. Client summaries and snapshots echo types 0x14, 0x15
or 0x16. The visit lifetime, drive ceiling, report count and final
receipt closure rules still apply.

### SF9 position experiment

Use `--calendar five3` on matching bench images to exchange the sender
at slots 3 and 18. Both use SF9 and start 80 ms into their second, five
seconds apart. The client now transmits at 18 and the tower at 3. Each
position keeps its original payload length, hop index and receipt offset.
Slot 3 uses 98 bytes with periodic 44- and 75-byte variations. Slot 18
uses 104 bytes. A difference can therefore implicate the position or
packet length. This comparison cannot isolate subsecond phase. Virtual
client grants require an ordered request and return. Use `five` for those
runs.

For a full receipt count on battery power, run a subsequent five-second
watch in the same authenticated visit. The first client snapshot carries
the previous completed watch ID and 30 one-byte counters in existing
padding. Each counter records uplink receipts received by the client at
that position. The tower records a `Z` row on a successful decode.
`diagnostics.closed_watch(previous, following, target)` combines the
counters with the tower's downlink receipts and checks them against the
previous watch. A missing snapshot leaves the full count unknown. Keep
the reported interval count and uncovered turns separate. The follow-up
watch has its own denominator. No data or receipt is retried.

Replay the two run folders with the same tower twin. Use the local
client inventory to keep each visit separate.

```sh
PYTHONPATH=tools python3.11 firmware/pair/diagnostics.py receipts NEXT_RUN --reference PREVIOUS_RUN --twin TWIN.json --node NAME
```

## Keep observation and intent separate

The [twin compiler](digital-twin.md) checks the entire desired network. The CLI binds a capture to its canonical plan digest, hostname, home network, site, node, enabled PPS access radio and desired generation. Use `--generation` and `--plan-version` for nondefault review images. With `--manifest`, every planned node's unsigned binary payload must also match the compiler manifest. The manifest comparison is a local consistency check. The USB bench session does not authenticate an installed configuration. Installed generation remains unknown.

Keep `tower.json` with the exact desired twin. The CLI rejects changed bindings, changed observations, bad session references, duplicate positions and incomplete sessions. Its checksum detects accidental edits. It provides no proof of origin. Never use a replay as permission to admit a client, renew a grant or change a radio. Treat local evidence, identities, channel orders and timestamps as private.

Use `--scenario` to project the same number of requests and reports onto a *different* validated regional twin. The recorded binding remains unchanged. Each 24-site case uses the simulator's own graph and next hops. Assume the viewer is attached at the primary directory site. Compare a healthy graph with the simulator's link cut between sites 1 and 2. Count one summary per reachable remote site every 900 seconds by default. A partition lowers offered traffic, so read unreachable sites alongside RF seconds.

The access budget assumes a 16-byte request, one or six reports and a 24-byte envelope per frame. It prices both the 16-byte link sample and the full 50-byte experimental report. The RF cap is five seconds per busy beat in this fixture. Guard time is listed separately. The SF9 route calculation wraps each direct object in a 24-byte parcel and counts all hops. The shared-link estimate can batch simultaneous objects. Route totals assume separate parcels, no retries, no ACK cost and no queue contention. These are airtime estimates. Confirm available turns and competing user traffic in a service replay before changing a schedule.

## Keep a controller history

The tower starts each diagnostic explicitly. The controller has no poller,
renewal timer or transmit queue. A snapshot requests one report. A watch
requests a finite number and stops. History reads and replay use no airtime.
An authenticated watch can renew the existing local listening window
within the original limit. A stored result cannot authorize another visit.

Use `--client-label` at local preparation and the same label when recording
a field request. This operator inventory label stays off air. The default
16-byte report remains sufficient for link counters. Request 50 bytes
with `--extended` only for timing and packet maps. These are diagnostic
payload sizes. The stress fixture still runs the full scheduled exchange.

Using the offline example above, replay a saved capture into a dedicated
private database. Repeating these commands leaves the counts unchanged.

~~~sh
diag replay "$out/start" --record-to "$out/clients.db" --client-label demo
diag replay "$out/run" --record-to "$out/clients.db" --client-label demo
diag history "$out/clients.db" --virtual --client-label demo
~~~

On an authorized tower adapter, use the same selection with `prepare`,
then `snapshot --field --visit ... --record-to ...` or `watch`. Omit
`--virtual` for measured history. To retry a failed database write use
`replay RUN --record-to DB --client-label LABEL` with the same twin and
node. Replay never activates the client. Older captures without a label
need an operator attribution. Retain the private capture for full replay.

The [controller module](../../firmware/pair/controller_diagnostics.py)
writes one versioned SQLite row per completed request in a transaction.
An identical import does nothing. Conflicting assignments fail. Its JSON
readout covers the newest 20 requests for that label, observation source
and exact desired plan, generation and tower. Keep the original twin to
query older generations. The label is local inventory information. The
desired image digest does not prove which configuration is installed.

A future controller can consume the same versioned summaries. They contain
counts, signal readings, carrier and timing decisions, and capture digests.
No visit secrets, hop list, raw frames or transmission permissions are
copied into history. A missing report leaves a hole in two-ended coverage.
Use `confirmed / covered` with `outside` alongside it. `horizon` is only a
stored listening estimate. A reboot, lost response or physical change can
invalidate it. Recheck the actual visit before a new request.

## Authenticated field visit

The T096 can now run on battery between local preparation and the end of a walk. The field profile is called **QKA** in captures. USB remains the trust boundary for commissioning. A controller and Internet connection are optional.

1. On a trusted operator computer, choose the desired twin and its review manifest. Check the physical identities of the tower and client, their firmware, recovery images and installation receipts. Both radios must have antennas and be cleared for the test. Start with a charged client battery.
2. After normal USB admission, the operator's adapter opens only the verified T096 port for `prepare`. Supply a fresh private file path in ignored storage. The client receives a fresh 32-byte key, coarse host UTC and a randomly selected rendezvous center. It starts receive-only listening. The host key file is private to the operator. Keep it out of captures, command arguments, version control and shared evidence.
3. Disconnect USB without interrupting power. After local preparation the tower needs only its own USB connection, the matching twin and the private visit file. Its PPS lock gates every run. No client GNSS fix or second serial port is needed to schedule an exchange.
4. Use `snapshot --field` for a 16-byte summary. Use `watch --field --extended` for six 50-byte reports. Either size works with either lease. The client listens again after cooldown. Keep the setup unchanged during a run. Missing reports stay unknown. A watch does not automatically retry the activation.
5. After the walk, close a RAM visit from the client console with `!` or let it expire. For a saved visit, use the [recovery controls](#reboot-recovery). Keep the antenna installed until the run has ended. A tower-side abort stops the tower. It cannot guarantee immediate cancellation at the client across a lost link. One previously authorized holdover beat can remain. A RAM visit loses its key at reboot and requires fresh preparation. Remove expired key files from the operator's private storage.

The [CLI](../../firmware/pair/diagnostics.py) accepts a trusted local `field_port(role)` context manager from the hardware owner. Role `T` is used only for preparation. Role `H` is used for an actual run. Neither the stock CLI nor a capture can select an arbitrary port. Example command shapes for an adapter calling `diagnostics.main(field_port=...)` are shown below. The adapter supplies local identity and ownership checks.

~~~sh
owner-cli prepare "$private/visit.key" --node solo --twin "$twins/solo.json" --manifest "$manifest"
owner-cli snapshot "$private/near" --field --visit "$private/visit.key" --node solo --twin "$twins/solo.json" --manifest "$manifest"
owner-cli watch "$private/far" --field --extended --visit "$private/visit.key" --node solo --twin "$twins/solo.json" --manifest "$manifest"
~~~

### Limits and wire behavior

By default a visit has a **30-minute** receive window and permits at most eight accepted starts. Listening uses repeated long RX windows, with short gaps during radio reset. This mode is for short tests. It is unsuitable as a normal sensor standby schedule. The client refuses a run too close to expiry. Its local elapsed clock checks activation time within two seconds of the USB time estimate. That coarse check has no role in slot timing. Only the tower requires PPS. After a valid activation, the client uses the carrier estimator, requires the authenticated first busy carrier and allows the existing bounded single-loss holdover.

The [field codec](../../firmware/pair/field.h) uses the [Monocypher authenticated encryption API](https://monocypher.org/manual/aead) with XChaCha20-Poly1305, a 32-byte key and a 16-byte tag. The first 108-byte SF8 training carrier conveys the encrypted UTC start, duration, reading size and 32-center permutation. Its 13-byte clear header and 16-byte random session prefix are authenticated. For each frame the 24-byte nonce combines the prefix, four-byte run ID, two-byte turn, data or receipt flag and transmitting role. Integers on the wire are little-endian. Each run uses fresh random material. Receipts occupy exactly 16 bytes as tags over an empty message under their own turn and direction.

The client checks the initial tag, shape, center permutation, clock window and previous accepted interval before changing its active schedule. Each accepted request consumes the interval plus cooldown even if training later fails. All following carriers and test packets are authenticated before use. This pairwise credential authorizes only a timed diagnostic exercise. No long-lived identity, application service authorization, routed command, remote configuration write or encrypted chat service is implied. Local USB and host storage must remain trusted. Replay files contain decoded evidence and their local checksums cannot independently prove radio origin.

### Iterate without reconnecting the client

For longer RAM-only field work, add `--field-hours 1`, `2` or `4` at **local USB preparation**. Each accepted activation renews the client's 30-minute listen window from the start of that run. It cannot exceed the original hard deadline or 128 starts. A missed request never renews the client. The host advances its conservative estimate only after a valid report. Retain the private visit file and its adjacent `.lease` locally. A single visit without this option still has its original 30 minutes and eight starts. Long listening consumes battery.

### Reboot recovery

For a battery trial, provision a T096 over trusted USB with a fresh private file. This example allows four hours of listening at the default −9 dBm ceiling.

~~~sh
owner-cli prepare "$private/walk.key" --durable --field-hours 4 --node solo --twin "$twins/solo.json" --manifest "$manifest"
~~~

* **Saved settings.** QL2 stores the visit key, rendezvous center, issue time, 1, 2 or 4 hour limit and drive ceiling. The operator file becomes usable only after `QL2 LISTEN`. The absolute deadline never slides. The client can accept up to 128 fresh invitations. It does not need to hear one every 30 minutes. Without `--durable`, QL1 keeps the RAM-only behavior.
* **After reboot.** The T096 waits five seconds for wired recovery. An intact local record for this firmware and board permits startup. `UTC WAIT` needs three consecutive valid GNSS RMC seconds to check expiry. If time stays unavailable for two minutes, the screen shows `SETUP` and continues to check UTC while accepting wired setup. No GNSS fix is required for uninterrupted listening after USB preparation. Keep host and GNSS UTC accurate. The RMC check cannot detect a spoofed clock.
* **Rejoin.** `LISTEN` searches the provisioned channel. Idle radio resets are placed about four seconds after an invitation boundary. A missed invitation costs no journal entry. Each accepted start commits the next permitted time before transmission, including the full reservation and 12 seconds of cooldown. After interruption, send a new authenticated request once that reservation ends. A reset never resumes a slot, power command, timing estimate or receipt bitmap. Calendar, hop order, duration, report type and requested drive arrive in each fresh request.
* **Stop.** A successfully received `--end-visit` consumes the final permission at activation. Over USB, send `!` and wait for idle. This pauses a saved visit until restart. Send `QL CLEAR` and require `QL2 CLEARED` for permanent revocation, or `LC REBOOT` for a controlled watchdog restart of an open visit. A missing or expired key needs trusted wired provisioning. The client never enrolls from an unsigned broadcast.

The [flash journal](../../firmware/pair/t096/visit_store.c) occupies one 4 KiB page. Only explicit USB provisioning can erase and replace a known page. Expiry and logical closure leave the key readable to someone with physical access. Keep the device, full readbacks and visit files private. Damaged pages, a different build or a different board require reviewed recovery. This test mechanism adds no RF packets. Continuous receive uses battery.

### Multiple clients

Use one visit file per client. The second preparation can exclude the first listening center with `--apart-from`. Each preparation uses a different key. Only the selected client participates in a watch. This is a sequential test fixture with a single radio at the tower. Do not run two tower commands concurrently.

~~~sh
# Each local operation uses the named board's verified owner adapter.
owner-a prepare "$private/a.key" --field-hours 4 --max-client-dbm 0 --node solo --twin "$twin" --manifest "$manifest"
owner-b prepare "$private/b.key" --field-hours 4 --apart-from "$private/a.key" --node solo --twin "$twin" --manifest "$manifest"
# Subsequent runs require only the tower port and the selected local credential.
tower watch "$private/a-baseline" --field --visit "$private/a.key" --extended --calendar alternate --reports 10 --node solo --twin "$twin" --manifest "$manifest"
tower watch "$private/a-next" --field --visit "$private/a.key" --extended --calendar alternate --reports 10 --client-dbm -6 --node solo --twin "$twin" --manifest "$manifest"
~~~

A watch takes 1–59 reports. The default is six. The radio schedule lasts 10 × (reports + 4) seconds including training and the final return beat. An empty slot or missed report still counts. Allow the tower to return to idle and observe the 12-second cooldown. Account for the next ten-second boundary and local clock checks. A longer watch amortizes activation and training. A new request can change duration, calendar, report size and power after the existing run ends. An authenticated `--end-visit` marks the **final** run. The client consumes this flag at activation and stops listening when the run finishes. A lost request cannot close a remote visit. There is no mid-run reconfiguration or remote emergency stop.

| Calendar | Positions 7 and 9 | Purpose |
| --- | --- | --- |
| `base` | SF8 then SF9 | Original calendar |
| `five` | SF8 then SF9 | Two snapshots and two responses per frame. Reverse directions at 22 and 27. |
| `five3` | SF8 then SF9 | Five-second diagnostics with SF9 senders at 3 and 18 exchanged |
| `swap` | SF9 then SF8 | Keep both 104-byte payload lengths, roles and hop indices fixed |
| `alternate` | Base on the first measured beat, swap on the second, repeat | Compare conditions seconds apart in one run |

An even report count balances the alternating calendar. The final busy frame has no following full report. Its five-second snapshots are still observable. `link_losses.py` separates actual maps under `mapping` and `mapped_pos`. Compare denominators before comparing rates. Each validated receive at the tower can now produce a local signal sample with its turn number, RSSI and SNR. These readings require no uplink bytes. Signal statistics describe successful decodes only.

The two high bits of the encrypted count select the calendar. The low bit of the size field marks the final visit. The client echoes both in bits 5–3 of report flags. The original count, size and flags remain unchanged for the base map and default choices. No extra frames, larger reports or extra receipt bytes are required. The optional duration ceiling is local only. A reboot always cancels the current run. Only the same device and firmware can reopen a saved listening window.

### Compare field runs

Use [field_series.py](../../firmware/pair/field_series.py) to compare several settings offline. Supply the captures in test order. Keep one client in one position per comparison. The twin identifies the receiving tower. It cannot identify a client or determine where it was.

~~~sh
python3.11 -B firmware/pair/field_series.py "$private/a-baseline" "$private/a-next" \
  --twin "$twin" --node solo --manifest "$manifest"
~~~

Each row gives the report count, total tower uplinks and median RSSI of decoded uplinks for the **whole run**. Those columns repeat for each calendar. The calendar columns count only intervals with a following client report. Each reported interval has 15 uplinks, 14 downlinks and one opportunity at each of positions 7, 9 and 17. The last position is an unchanged SF10 control. Outside counts scheduled turns without a following report, including 29 on the final beat. Missing reports can bias receipt rates. Check all tower arrivals alongside them. Add `--json` for separate return counts, bracket flags and timing decisions. A comparison never changes a radio setting.

### T096 field panel

The 80 × 160 TFT displays the last two hex digits of the local board ID, radio state, busy beat number, last successful receive level, SF and SNR. The five rows of six lamps run left to right, starting with the blue carrier. Green means a valid downlink, amber a returned uplink receipt, red a missed event and dark a pending or unobserved slot. RX and ACK are cumulative over this run. The final extra beat is included in the screen totals. The footer shows SR, MR or LR for a PHY trial or A or B for the original maps, client drive in dBm and whether visit listening is enabled. LAST holds the completed run and STOP indicates an interrupted run. A signal reading on a retained page is historical.

The screen uses its own SPI peripheral. A redraw has a 60 ms budget and uses an indexed buffer plus a small DMA buffer. Only positions 4, 10, 16 and 25 are eligible for a busy-beat refresh, and the next slot must be more than 160 ms away. Startup, listening, initial acquisition and completion can refresh separately. A display transfer error disables updates until restart. The client needs no display acknowledgement to run.

### Client drive during a diagnostic visit

The default `lab` image supports four T096 drive settings, −9, −6, −3 and 0 dBm. The tower stays at −9 dBm. These are [SX1262 command settings](https://github.com/Lora-net/sx126x_driver/blob/master/src/sx126x.c), with no measurement of radiated power. Keep the local ceiling and requests at −9 unless higher settings have been cleared for that setup. The original battery tests used only −9. See the [bench records](../two-node-results.md) for the settings tested on air.

For a [fixed-drive build](radio-images.md), both radios must use the same explicit profile. Preparation and each activation must request that exact setting. The following defaults apply to `lab` only.

On trusted USB, the operator can add `--max-client-dbm -6` to `prepare` to permit one step above the default. This ceiling lasts only for that visit. The tower can then request `--client-dbm -6` for one authenticated snapshot or watch. Omitting the request always selects −9, including on the next watch. Without an explicit ceiling the client refuses every increase. There is no autonomous power control.

The top two bits of the local center byte set the ceiling. The top two bits of the encrypted report size request the step. The client checks the ceiling before accepting a start, programs the radio once in standby and echoes the step in the report flags. Both the tower and replay check that echo. It confirms the software setting only. Zero preserves the original encoding. Older firmware rejects nonzero requests. Report sizes, receipt sizes and slot timing are unchanged.

### Investigate losses across watches

Use completed captures with distinct session IDs, a common source and the same client drive. Keep each placement separate.

~~~sh
python3.11 -B firmware/pair/link_losses.py "$private/w1" "$private/w2" \
  --twin "$twins/solo.json" --manifest "$manifest" --node solo
~~~

The [loss analysis](../../firmware/pair/link_losses.py) counts scheduled uplinks and downlink receipts at the tower separately. It breaks each down by SF, center, slot position, time after the second boundary and watch. Receipt phase refers to the parent data slot. Use `witnessed` and `witnessed_missed` to restrict the denominator and losses to client-reported sends. A failed downlink can suppress a receipt. The last beat and gaps in reports remain visible in scheduled counts.

For [RxDone with or without a CRC error](https://github.com/Lora-net/sx126x_driver/blob/master/src/sx126x.h), the tool subtracts the modeled frame end using an HTV4 transmit target in the same second (or the preceding turn when all three slots are uplinks), then subtracts the median of at least five good receptions of the same kind, SF and length. This tests whether failures finish unusually early or late. A missing edge has no timing result. These relative measurements cannot establish the client clock offset or the cause of corruption. Avoid inferring a bad frequency from one randomized order. SF, packet length and time within the second are partly coupled in this calendar.

### Compare two positions

Use `compare CURRENT --reference PREVIOUS` with the same twin for both. The CLI reports uplinks received at the tower and receipts returned for tower downlinks, separated by SF. A dash means that the calendar has no samples in that direction. The reported RSSI and SNR cover only successful diagnostic returns and the last valid receive in each measured client interval. Compare like receiver and SF. Neither signal sample describes missed frames. The summary has aggregate counters only. The extended maps can localize lost downlinks and lost returns. The last busy beat carries the previous report and has no client report of its own.

Replay and planning read the tower file without a visit key. A field run has no independent client log, so `verify` requires a separate two-ended test. The comparison does not modify simulator loss defaults or infer a coverage radius from the observations.

## Original QK9 bench and shared report format

Both boards must first be armed locally for QK9. The hardware entry point is `diagnostics.main(attach)`, where the operator's adapter supplies already identified and exclusively owned ports under the existing [bench checks](../two-node-test.md). The standalone CLI requires `--virtual` for new captures. No generic port discovery, raw transmit or shell command is exposed.

After three training beats, the tower embeds one request in its first active carrier. The Nordic can report only after that carrier passes the session and payload checks. It returns the preceding interval at position 1 of each subsequent beat on SF8. The final beat carries the last report and its own measurements are outside the lease. A snapshot therefore takes two busy beats and a watch seven, plus training and arming time. A missed report expires. The ordinary one-carrier holdover rules still apply. Boards return to idle after the bounded test. A host abort uses the existing stop path.

| Bytes | Record |
|---|---|
| 0–15 | Link reading, type 0x11, request reference, beat, carrier flags, last valid receive position, SF and center, RSSI, SNR, downlink counts, uplink and receipt counts, missed carrier |
| 16–23 | Two little-endian 32-bit maps of valid downlinks and transmitted receipts. Bit 0 is reserved for the carrier. |
| 24–49 | Timing type 0x12, reference, beat, validity mask, signed 16-bit TX target span residual and five pairs of signed 16-bit RX and TX completion residuals in 16 MHz ticks |

The [encoder](../../firmware/pair/diagnostic.h) retains both completion events to preserve actual TX launch variation. This adds ten bytes to the proposed timing extension. The tower checks positions 4, 6, 13, 19 and 29 and screens **all** local TX brackets. A missing selected pair, wide bracket, excessive path change or ambiguous offset requires rechecking. The ±5 µs limit and 2 µs diagnostic reserve remain unchanged. A passing sample cannot qualify unsampled client events. The client PPS witness never sets a deadline.

Request and report bytes replace synthetic padding in fixed-length frames. Receipts remain 16 bytes. Production traffic may have no such space. QK9 uses a run ID, expected synthetic frame content and radio CRC. The separate QKA and QFA profiles authenticate the activation and diagnostic frames. Keep these commands confined to the authorized pair.

© 2026 Jonathan Yantis. MIT.
