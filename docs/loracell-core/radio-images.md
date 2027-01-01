# HTV4 and T096 radio images

The pair builder produces a **diagnostic application** for one HTV4 and one
T096 at a time. Each radio needs its own board image. Both use the same
profile. These builds exercise scheduled radio traffic and authenticated
diagnostics. [Auto-mesh](auto-mesh.md) runs separately in the simulator. W12 observers use the lab format only.

## Select a profile

| Build profile | HTV4 chip setting | T096 chip setting | Eligible for offline packaging |
| --- | ---: | ---: | --- |
| `lab` (default) | −9 dBm | −9 dBm, optionally −6, −3 or 0 with a visit ceiling | No |
| `field-5` | +5 dBm | +5 dBm | Yes |
| `field-10` | +10 dBm | +10 dBm | Yes |
| `field-18` | +18 dBm | +18 dBm | Yes |
| `full-22` | +22 dBm | +22 dBm | Yes |

The names refer to [SX1262 chip drive](https://www.semtech.com/products/wireless-rf/lora-connect/sx1262).
An external amplifier can change conducted output substantially. Check the
exact [HTV4](https://wiki.heltec.org/docs/devices/open-source-hardware/esp32-series/lora-32/wifi-lora-32-v4/)
and [T096](https://wiki.heltec.org/docs/devices/open-source-hardware/nrf52840-series/t096/)
variant and its amplifier input limits before selecting a setting.
Measure output, account for antenna gain and cable loss, and verify local
equipment and operating limits. In the US, [47 CFR § 15.247](https://www.law.cornell.edu/cfr/text/47/15.247)
includes different conditions for hopping and digital modulation.
Channel count alone cannot establish permission to transmit.
**Full chip drive is an offline build option.** It has no field clearance,
timing calibration or range result from the indoor low-drive runs.

## Build and verify offline

Use the SDK environments in the [two-node guide](../two-node-test.md).
Run each command from the repository root in its matching environment,
using a new output directory for each build. The paths below illustrate
`field-5`. Select the same profile explicitly on both builds.

```sh
python3.11 -B firmware/pair/build.py htv4 artifacts/local/htv4-field-5 --profile field-5
python3.11 -B firmware/pair/build.py t096 artifacts/local/t096-field-5 --profile field-5
```

Review `target`, `rf_profile`, `chip_dbm`, the source list and the application
digest in each `build.json`. The compiled marker must match the profile.
No station identity or visit key belongs in an application. Keep live
bindings, credentials and diagnostic records in private local storage.

For a hardware-free check, use the [virtual watch setup](diagnostics.md#try-a-watch-offline)
and run `diag snapshot "$out/fixed" --virtual --field --client-dbm 5`.
This checks packet selection and the handshake. The virtual radio models
neither the amplifier nor its timing.

## Verify a pair before a visit

On an authorized bench, read `LC PROFILE` on the idle USB console.
The expected replies for this example are `LC2G:PAIR:htv4:field-5` and
`LC2G:PAIR:t096:field-5`. Stop if either profile is missing or different.
Fixed-drive preparation requires `--max-client-dbm 5` and each activation
requires `--client-dbm 5`. Substitute the exact drive for other profiles.

The [diagnostic CLI](diagnostics.md) checks the corresponding positive
profile on each controlled endpoint. The firmware separates fixed-drive
preparation and activation (QF1, QF2, QFA) from lab requests (QL1, QL2,
QKA). Fixed builds reject legacy direct runs and mismatched activation
steps. Changing the profile requires a different build and fresh admission.
A saved T096 visit is bound to the device and build. The lab timing
calibration does not carry over.

## Package a reviewed application offline

Set `APPROVED_SHA256` to the lowercase SHA-256 of the clean application recorded during independent local review. Never take it from an untrusted bundle. The reviewer must verify the source and build inputs contain no keys, credentials, enrollment or private configuration. The digest identifies those reviewed bytes. It cannot detect a secret in an already approved binary or establish provenance on its own.

From the repository root, with a fresh output name outside the build directory, run the following example for a reviewed HTV4 field-5 build.

```sh
python3.11 -B firmware/pair/test_image_pack.py
python3.11 -B firmware/pair/image_pack.py htv4 field-5 \
  artifacts/local/htv4-field-5 artifacts/local/htv4-field-5.zip \
  --approved-sha256 "$APPROVED_SHA256"
```

The tool matches the board, profile, chip drive, binary marker, application bounds and digest against the receipt. It rehashes every source selected by the local pair builder. It refuses lab, W12, standalone and unknown images, unexpected files and existing destinations. The deterministic ZIP contains the application, normalized receipt, project and bundled library licenses, applicable provenance and SHA256SUMS. The command prints the ZIP digest. It excludes build logs and configuration files. Before redistribution, review the notices and terms for the exact SDK and linked components separately.

Packaging never contacts a board or authorizes installation, transmission or publication. Conducted output, antenna gain, EIRP, regional compliance and equipment authorization require separate verification.
