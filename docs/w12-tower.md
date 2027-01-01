# W12 timing and single-site experiments

The W12 uses its LR2021 to follow an authenticated [HTV4 visit](two-node-test.md).
It has no PPS input in this build. It boots silent. A trusted USB operator can
authorize a short RTT experiment or a passive observation. Tower service,
client admission, roaming and transmit holdover remain disabled.

## Clock and diagnostic visits

1. The observer accepts the short QL1 visit over USB and listens up to 18 s
   for a two-busy-beat activation. Use a fresh key, time, session ID and
   channel permutation for each run. Only the base calendar and minimum
   chip drive are accepted. No key or visit survives reset.
2. All five 10 s pilots must authenticate. The first (SF8) starts the search
   and is excluded from the rate estimate. Reports in pilots 2–4 give the
   sender's measured launch lag for pilots 1–3. The W12 extends the hardware
   80 MHz capture counter before converting to the 16 MHz estimator domain.
   Only SF7, 76-byte pilots with the same modulation train the fit.
3. The PToB W12 LoRa oscillator estimator fits rate in ppb and phase in ns.
   It predicts pilot 4 before using that pilot to correct the clock.
   The USB row `W12 UPDATE session error_ns fit_ppb applied_ppb accepted`
   records this decision, including rejections. Count the opportunities
   in a refused visit. The candidate rejects a nominal prediction outside
   ±5 µs. An accepted pilot moves the working anchor to the latest raw
   capture at nominal launch lag and subtracts the prediction error divided
   by 20 s from the fitted rate. The three measured anchors stay intact.
   The corrected clock schedules the radio. Raw DIO8 timestamps are retained.
   The green sidebar shows channel and SF. FIT NS in the main panel is the
   last pilot's prediction relative to a nominal 210 µs sender launch lag.
   Use the actual HTV4 C record for a held-out score. The value on the
   display includes launch variation, and a fixed receive bias cancels.
4. QL1 never transmits. A separate USB grant QR1 covers turn 126 only.
   QR2 covers turns 124, 126, 130 and 148, in order. The grant uses the
   same short payload plus a little-endian 32-bit command lead in 80 MHz
   ticks (0–80000). Only one responder may be invited on a given turn.
   Each return requires the current authenticated downlink, a valid clock
   and the original hop order. A failure ends the grant. Each 16-byte
   return has a 30 ms guard, −9 dBm chip setting and finite radio timeout.
   The external front end means chip drive is not measured radiated power.
   PA operation, antennas and local authorization require separate review.
5. A visit ends with a key wipe and a return to standby. USB question mark
   reports idle identity. An exclamation mark aborts the wait. Verify idle
   again before starting another run. Allow the HTV4 its full 12 s cooldown.
   A new visit always requires explicit local provisioning.

The timing build runs the radio owner on core 1 and Wi-Fi on core 0.
ESP-IDF keeps GPIO control in instruction RAM for the last NSS edge.
The owner shifts the finite SetTx command before its deadline and releases
NSS against a software read of the same free-running MCPWM counter as DIO8.
The LR20xx [SPI description, section 5.4.1.4](https://files.seeedstudio.com/products/100035909/v2/LR20xxDatasheet_V2_2.pdf#page=83)
describes which writes execute on the rising edge. EDGE records the target
and the before/after ticks enclosing the GPIO operation. TxDone still comes
from the physical IRQ. An invalid launch window retires the staged radio.
Wi-Fi never grants permission or supplies the clock.

## Isolate carrier encoding

The ten-second pilot changes format on an 18-beat cycle. The frequency
hops independently. Each format uses 500 kHz bandwidth, a 12-symbol
preamble, explicit header, payload CRC, normal IQ and LDRO off.

| Beat modulo 18 | SF | Coding | Bytes | Airtime |
| --- | ---: | --- | ---: | ---: |
| 0 | 8 | 4/7 | 108 | 112.768 ms |
| 9 | 8 | 4/6 | 76 | 73.856 ms |
| All others | 7 | 4/6 | 76 | 41.536 ms |

The five-pilot W12 visit excludes beat zero from its fit. The remaining
four pilots have identical PHY settings. Score a longer passive watch
with the full repeating cycle, including rate 4/7 on beats 18, 36 and 54.
Ordinary data can also be 108 bytes and always uses 4/6. The alternating
calendar moves two data positions and leaves every pilot unchanged.

For two-ended HTV4 and Nordic captures, `carrier.score` returns
`by_carrier_encoding`. Each bucket separates transmitter lag, calibrated
HeaderValid residual, HeaderValid-to-RxDone duration and RxDone minus
TxDone. All four measurements are in microseconds. Check sample counts
before comparing. The first pilot has no bracketing Nordic PPS interval.
Keep W12 and Nordic calibrations separate. For LR2021 timing, use one
pilot format per clock fit and key packet delay references by direction,
SF, bandwidth, coding, payload length and timestamp event.

## What the timing comparison measures

Match the HTV4 TxDone, W12 RxDone, W12 TxDone and HTV4 RxDone to the same
session and turn. Use the measured HTV4 clock rate and the W12 fitted rate.
Subtract the W12 turnaround time from the HTV4 elapsed interval for effective
RTT. The half difference of the two directional intervals estimates relative
phase plus half the directional asymmetry. Report missing invitations,
unmatched returns, acquisition failures and incomplete visits separately.
Calibrate by board and modulation on earlier visits, then score later ones.
The replay also reports two additional comparisons against the schedule.
`uncompensated_us` is the raw 80 MHz elapsed time between the last two
SF7 pilots minus their actual transmit interval. Compare its magnitude
with the corrected `holdout_us`. For the return, `arrival_residual_us`
compares the HTV4 receive edge with the scheduled end after subtracting
the earlier board and SF median reverse delay. This second check includes
local transmit jitter and depends on the same calibration.
A small centered residual does not establish absolute ±5 µs accuracy. That
requires a separate witness and an error budget for asymmetric delays.

## Single-site IP bench

The optional isolated AP and station exchange 96-byte local UDP probes and
echoes. Packets include the most recent session, turn and hardware capture.
They convey observation metadata only. There is no IP command path into the
LoRa scheduler. The station uses its own timer to measure round trips. Probes
run about 20 times per second for up to 20 minutes, with a single station,
one random SSID suffix and a fresh 128-bit random WPA2 passphrase encoded as
32 lowercase hex digits. Use distinct random bytes for the eight-character
hex SSID suffix. Credentials are RAM-only and must stay out of logs.

Use WSA on the AP and WSS on the station, a space, then the suffix and
passphrase concatenated. A board keeps its AP or station role for the boot.
Use WS? to poll counters and WS0 to stop. The same role can restart when
the old socket and radio have stopped. The 20 minute limit applies per start.
A failed stop blocks reuse. Each association starts a new receive sequence
baseline. This lets a restarted station send from sequence 1 to a running
AP, and lets a restarted AP join an existing sequence. Lost and duplicate
counters already recorded on the running endpoint are preserved.
Compare received datagrams with sent
datagrams after accounting for in-flight probes. The station reports mean
and worst RTT in µs, the number exceeding 30 ms, local and remote observation
changes, and free and minimum internal heap. No internet route is used.

For a client watch, QW1 takes the session ID (little-endian u32), busy beat
count, pattern and 32 channel indices in hex. It observes the public
calendar without the client's key. A bit in OBS records only a CRC and clear
header match on a data turn. Count authenticated uplinks and receipts at
HTV4 separately. An extra observed copy is an opportunity for diversity.
It is not proof that the network delivered an extra message.

The [passive adapter](../firmware/pair/passive.py) checks that every
frequency, spreading factor, length and start matches the requested
receive map. Both mixed five-second calendars use the base PHY map
on existing W12 listeners. The SR, MR and LR experiment calendars require
an updated listener. Their QW1 pattern values are 5, 6 and 7. An older
listener rejects these values. Neither the profile code nor the received
packets grant permission to transmit. The adapter assigns directions from the
actual plan during replay. Missing rows, timeouts and rejected packets
stay visible. This changes neither QL1 nor the separate RTT permissions.

During a passive watch, PILOT holds the timing channel and SF for the
ten-second frame. CARRIER shows whether the pilot was received. RX counts
clear-header and CRC matches including pilots. It never counts a receipt
or certifies delivery. Dashes in the sidebar mean the radio is idle.

The three pairs of larger lamps keep their positions across all frames.
On the five-second calendars the pairs correspond to these physical slots.

| Left | Middle | Right |
|---|---|---|
| 0 pilot · 1 report | 7 snapshot · 12 echo | 22 snapshot · 27 echo |

A dot is pending, a solid lamp is a reception and a dash is a miss. The
first three frames have only the pilot. The report starts after the first
busy frame. On earlier calendars the indicators show the same positions
even when those positions have different roles.

The three lower rows each have eight lamps. Their assignment changes once
per frame and matches across observers. The screen task shuffles only
the display positions. The receiver publishes a small snapshot once per
second in the busy phase and after the final turn. The newest snapshot
replaces any queued one. The radio still follows every scheduled frequency.

## Interface control and the digital twin

Work at an idle visit boundary. The [desired plan](loracell-core/digital-twin.md)
retains every configured slot and role through an administrative shutdown.
The [host adapter](../tools/loracell_w12.py) takes an already authorized,
exclusive USB exchange for each of two W12s at one site. The caller verifies
each device and boot, sets a read deadline and returns one matching ASCII
reply per command. It must never log requests. This adapter opens no ports.

| Desired interface | Stop | Enable | Read back |
| --- | --- | --- | --- |
| `lora0` | `WL0` parks the radio | `WL1` permits fresh local visits | `WL?` returns the display cell and enable bit |
| `tower-wifi` | `WS0` | `WSA` or `WSS` with the site credential | `WS?` returns administrative and association flags plus counters |

Call `W12Site(plan, exchange)` once for the authorized pair and use
`apply(candidate)` on each interface edit. It checks the cell labels before
changes and reads back both endpoints afterward. If both ends should be
up, both receive counters must advance. An up AP with a stopped station
can be administratively correct and disconnected. On timeout, retain the
desired revision, call `observe()` and reconcile. The operation spans two
devices and can finish only partly. A repeated edit reconciles drift.
If the host loses the RAM-only credential, explicitly stop both Wi-Fi
interfaces before re-pairing. A simultaneous stop also retires the credential.

These controls are volatile. Reconcile after each reset. Wi-Fi starts off,
and LoRa starts parked and available for local visits. No command enables
autonomous TX. This readback covers only interface state and the cell
label. The twin's PPS, routing and directory requirements remain unfulfilled
on a timing observer. Keep the full configuration deployment gate closed.

## Source and limits

The oscillator kernel in main/esp_sk_fit.h is an unmodified MIT snapshot
from PToB firmware/w12/main/esp_lora/esp_sk_fit.h by Jonathan Yantis,
SHA-256 39ebf009cedb4f2499f9fd8b52c4648b2cb642bf7a4ebaf0d9efdfea80ad3696.
The snapshot is identified by content because the file was a local addition.
No sibling source checkout is needed. The separate host-only tower calendar
in schedule.h models a later service grant, expiry and 60 s projection.
It has no live transmit authority.

## Replay a captured visit

From the project root, run
`python3 firmware/pair/w12/replay.py RECEIVER VISIT [VISIT ...]`.
Each visit directory contains a tower.jsonl trace from field.run, one
RECEIVER.txt file with the USB W12 rows and a visit.json manifest with
the active receiver, mode, lead, confirmed turn list, receiver boot records
and image digest. Supply an earlier visit per --calibrate option to compute
per-image, per-board and per-SF medians. Keep all captures local. This
tool checks transcript consistency, and assumes trusted local collection.
A tower confirmation can outlive a missing W12 timestamp. Check `matched`
and `unmatched` alongside `confirmed` before interpreting timing. An
incomplete receiver transcript cannot establish completion. A conservative
two-way check uses a 2 µs reserve. It marks magnitudes over 3 through 5 µs
for a recheck. Report calibration sizes and rejected runs alongside
centered results.

## Reproduce offline

From the LoRaCell root with a C11 compiler and assertions enabled, run

```sh
(
  cd firmware/pair/w12
  tmp=$(mktemp -d)
  cc -std=c11 -Wall -Wextra -Werror -Wno-unused-function -I.. -I../../htv4/main \
    test.c ../plan.c ../vendor/monocypher.c -lm -o "$tmp/test"
  "$tmp/test"
  cc -std=c11 -Wall -Wextra -Werror -I../../htv4/main \
    main/w12_preview.c main/w12_ui.c -o "$tmp/preview"
  "$tmp/preview" > "$tmp/pilots.ppm"
)
```

The preview checks all 30 positions across 60 busy frames and both cell labels.
The C test uses synthetic keys and timestamps. It covers a +10 ppm clock,
clock expiry, counter rollover, pilot losses, a tampered downlink, four authenticated returns, a simulated
200 µs effective RTT and 121 scheduled operations including one withheld receipt.

For the app, activate a clean [ESP-IDF v5.5.5](https://github.com/espressif/esp-idf/releases/tag/v5.5.5)
checkout with submodules and ESP32-S3 tools. Set `RADIOLIB` to the absolute
path of a clean [RadioLib 7.8.1](https://github.com/jgromes/RadioLib/tree/2325a38a89dd0f0e402c19f67fe910111da1e246)
checkout. Run `python firmware/pair/w12/build.py` with the SDK interpreter.
The builder checks both revisions, compiles in a temporary tree and writes
an app, license, log and receipt to a fresh ignored directory under
`artifacts/local/`. The app must fit 1 MiB. Ignore generated flash commands.

To label observers, point `LC_W12_LABELS` at an ignored local JSON object.
Each key is the lowercase hex of an eight-byte BLAKE2b digest of the six
raw factory MAC bytes. Values are display cell numbers from 0 to 255.
Keep the mapping and image local. An unlisted unit shows `C--`.
The displayed label has no effect on credentials or cell selection.

See the separate [A/B bench](w12-ab.md) for the rollback profile and layout.

## Before hardware use

Verify the Meshnology W12 V0.2 ESP32-S3 16 MiB board and
[schematic](https://wiki.meshnology.com/assets/files/W12-MB-V0.2(1)-b62d4b0929d59c1a3c9ca5847eb65bf8.pdf).
SPI uses CS8, SCK9, MOSI10, MISO11, reset12 and BUSY13. LR2021 DIO8
feeds GPIO14. GPIO4 powers the GC1109, GPIO3 stays low and DIO11 enables
RX. DIO9 selects LF TX only on a diagnostic return. DIO10 stays low.
The SPI owner restricts TX FIFO writes to one 16-byte receipt at a time
and enforces a finite SetTx timeout.
The wiring and RadioLib setup follow the public PToB W12 receiver at
revision `1b5130efe60546a7ffb628448a0596172e2dc376`, particularly
`docs/w12/lr2021.md` and `firmware/w12/main/w12_lora_radio.cpp`.
See also the [Semtech LR20xx command reference](https://files.seeedstudio.com/products/100035909/v2/LR20xxDatasheet_V2_2.pdf).
RadioLib is MIT, © Jan Gromeš. Shared field authentication uses
[Monocypher](../firmware/pair/vendor/provenance.md).

Installation requires separate approval, exact identity and ownership,
verified recovery, bounded drain, app-only bounds, readback and protected
prefix comparison. First establish receiver interoperability and captures.

Use a separate physical witness before qualifying clock accuracy. Additional
tests are needed for oscillator holdover, handoffs, admission and live tower
service. Maintain separate evidence for each board.

Copyright © 2026 Jonathan Yantis. MIT.
