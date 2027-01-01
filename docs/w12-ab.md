# W12 A/B bench and future distribution

[Timing observer](w12-tower.md) · [Controller history](loracell-core/diagnostics.md) · [Twin](loracell-core/digital-twin.md)

The A/B build tests whether a W12 can start a trial image, return to its last
accepted image and keep its factory recovery app. Both slots initially contain
**identical application bytes**. A trusted local USB operator controls the trial.
There is no network image receiver, signing service or remote boot command.

## Build and check offline

From the repository root, run the partition and USB control tests with
Python 3.11 and a C11 compiler. The host fixture exercises the firmware's
trial commands and expiry timer without a board or ESP-IDF.

~~~sh
python3 firmware/pair/w12/test_ab.py
~~~

Use the [W12 build environment](w12-tower.md#reproduce-offline) to build
and verify the rollback profile.

~~~sh
python firmware/pair/w12/build.py --ab
# Set bundle to the output directory printed by the builder.
python firmware/pair/w12/ab_check.py "$bundle"
~~~

The builder emits the application, second-stage bootloader, binary partition
table, decoded table and a receipt. The checker compares binary boundaries,
chip and flash fields, digests and application identity. Its output alone
cannot establish running boot state or authorize an installation. Without
`--ab` the builder produces the existing factory application profile.

## W12-AB1 layout

The [partition table](../firmware/pair/w12/w12-ab.csv) is for the 16 MiB W12
ESP32-S3 only. The bootloader starts at zero and the table at 0x8000. The
initial migration changes those two areas and adds the three marked entries.
Every offset below is a byte address.

| Partition | Start | Capacity | Purpose |
|---|---:|---:|---|
| nvs | 0x009000 | 24 KiB | Preserved |
| phy_init | 0x00f000 | 4 KiB | Preserved |
| factory | 0x010000 | 1 MiB | Preserved recovery app |
| ptob_cfg | 0x400000 | 24 KiB | Preserved configuration |
| **otadata** | 0x406000 | 8 KiB | Two selection sectors |
| **ota_0** | 0x410000 | 2 MiB | Slot A |
| **ota_1** | 0x610000 | 2 MiB | Slot B |

Leave gaps and the area at 0x810000 and above untouched. Require blank
destination ranges, a matching protected prefix and verified factory recovery
before migrating a board. Keep an exact-device bootloader and partition-table
recovery record. Verify each write by reading it back, and check the entire
protected application and data ranges separately. A bootloader or partition
table replacement can require wired recovery if interrupted. The later
inactive-slot mechanism does not make the initial migration power safe.
Never run a generated whole-device flash command against an installed unit.

The HTV4 has a different layout with two 1.25 MiB OTA slots and an 8 KiB
selection area. Its bootloader policy needs separate verification. The two
targets must never share an application just because both use an ESP32-S3.

## Local acceptance

Use a verified, exclusively held serial port on an idle board. Verify the
device identity and image digest for each fresh boot. A USB question mark
reports the boot token. It is a stale-session guard over a trusted physical
connection. Only the new profile implements these commands.

| Command | Effect |
|---|---|
| `WU?` | Reads current slot, state, alternate slot, state and boot token |
| `WUV <boot>` | Accepts the pending image after local checks |
| `WUR <boot>` | Restarts a pending image without accepting it to test rollback |
| `WUT <boot>` | Starts a trial of the identical alternate copy from a valid slot, with both interfaces down |

A pending boot permits identity, cell and slot checks. It withholds radio
visits and Wi-Fi setup. A responsive, unconfirmed observer restarts after
120 seconds. A hung CPU still requires a reset. Under
[ESP-IDF rollback](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-reference/system/ota.html),
the next boot abandons the unconfirmed image. States 1, 2 and 4 mean pending
verification, valid and aborted. The query reports −1 when no state is
available. Factory fallback runs the preserved observer and lacks these
A/B commands. No eFuse or anti-rollback policy is enabled by this profile.

On the first board, verify A pending, accept A, try B and withhold approval.
Verify A returns valid and B is aborted. Try B again, accept it and verify
both slots are valid. Check the cell label and reconcile administrative state
with the twin. Only then repeat on the second board. A successful trial
shows boot selection and fallback for these copies. It does not qualify a
different application, an interrupted bootloader write or a remote updater.

## Future hop-by-hop transport

1. Publish one signed manifest per compatible image. Match target, board
   revision, radio front end, flash layout, bootloader requirements, release,
   byte length and digest. Keep credentials, cell labels and operator policy
   outside a shared release. Today the optional display map is build-local.
2. Transfer once per site and compatible image. Use tower Wi-Fi for local
   fan-out. Only a selected upstream node fetches missing blocks over LoRa.
   Cache on approved controller storage. Avoid overwriting the running slot,
   the previous accepted fallback during a trial, or the configuration.
3. Use bounded, resumable blocks and a missing-block bitmap per neighbor.
   Verify a block before forwarding and verify the signed release at every
   destination. A forwarding node can serve an object without installing it.
   Use rate-limited spare turns after timing, receipts and operational traffic.
   A link change or interface shutdown pauses transfer. Resume by digest.
4. Separate download from activation. Drain one radio, retain a working
   management path and require local health checks before accepting the new
   boot. A failed canary stops the wave. Track desired release, verified
   bytes, running slot and last accepted version separately in the twin.
   Never use a client diagnostic report to trigger an installation.

For scale, an illustrative 796,672-byte object needs 4,527 fragments at
176 useful bytes each. At one successful fragment each ten seconds that
is **12 h 34 min 30 s per link**, before loss, contention or staging.
This borrows a [configuration study](loracell-core/digital-twin.md) payload
budget. Firmware needs its own transport and validation. Compare compression,
base-specific deltas and local delivery before committing airtime. Prefer a
local upload for large updates when available.

Copyright © 2026 Jonathan Yantis. MIT.
