# Hardware sources for the simulations

The original studies cited files in PToB. These notes retain the assumptions and
source identities for that work. The model runs independently of the hardware
source tree. Hashes below identify the files reviewed at extraction time.

## Configuration snapshots

The following three MIT-licensed PToB files are unmodified historical references.
The two Bluetooth settings preserve the relative links in the frozen QK study.
The partition table supplies the 0x140000-byte application slot for the size check.
The controller build uses none of these files as live configuration.

- [firmware/w12/sdkconfig.defaults](../firmware/w12/sdkconfig.defaults)
  `ca858b744049bd51c3604bf425fe406b8d91b51032d36c97d368a797d145450c`
- [firmware/t096/prj.conf](../firmware/t096/prj.conf)
  `e94b0f79ba697d78589af9aef0ac4adc4e09c7baac64482052ebf9e1250571fb`
- [firmware/common/provisioning/esp/hv4.csv](../firmware/common/provisioning/esp/hv4.csv)
  `4513a8ffdbd3736793144395f5f5c613f931b735284c98b5c8555c824b0cd9d5`

## Radio timing

In the Heltec V4 driver the SPI queue runs at 2 MHz with a 30 ms BUSY
timeout. The Nordic path uses 8 MHz SPI. The 7.5 ms BLE interval and the
Nordic preparation logs in the [guard study](qk-guards.md) describe host
activity. Fixed500 timestamps are packet events. None measures the full
guard time or demonstrates the QK synchronization target.

PToB source paths and SHA-256 digests

- `docs/t096/lora-protocol.md`
  `d66455a5c58cd0edf7890a3a3cf643317fff96973db932a415b7792ed065db1f`
- `evidence/lora/2026-12-11-fixed500/README.md`
  `328651fcfa4cdd4daaaf26a27fad18ac4714c108c90145595c680e8ed0e99f7e`
- `firmware/hv4/main/sx1262.inc`
  `f911e0fdd52439252669783521072f4a87321c6b64241d46d9f4c6b44472f871`
- `firmware/t096/src/lora_hw.c`
  `7e1b865647291c20b53c3cf757323b4a28dcdc104ab77bc7f9f6ad0b2e91549d`
- `firmware/t096/src/rc9_probe.inc`
  `b6410cc008f1780dc987b1776ff34ac0cbba9580a3e95aff960d62a09f282eeb`
- `firmware/t096/src/rc_field_transport.inc`
  `912fad3271060a0f0e8710ddadb26b6fa388dbc7bf50488baa02d7284f67c0da`
- `firmware/w12/main/w12_lora_radio.cpp`
  `7bcff764ff7d783a975bac2c862b796fe91561d782c1a521175e8ffe299b863a`

## Boards

The Heltec V4 R2 study uses an ESP32-S3 and a 2 MiB PSRAM allowance.
The [memory study](loracell-controller-model.md) lists the target-specific
PSRAM settings. The hardware examples for T096 and HT1 have different
front ends. Their port details are context for the [proposed client](qk-v1.md).
The R2 probe uses its [own defaults](../tools/loracell_r2/sdkconfig.defaults)
with a separate [ESP-IDF v5.5.5 setup](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/get-started/index.html).
The emulator and site build need no ESP-IDF installation.

PToB source paths and SHA-256 digests

- `docs/ht1/build.md`
  `121085ffa85b39935ec6e1baec47352e25b37883fa47edcd63fd08399287b24d`
- `docs/hv4/build.md`
  `6d59634774e6b941eb29608c45f7b8865ba6c777c67b3e62b8594dbc1d8d2e56`
- `docs/t096/build.md`
  `8a98e1897002c4166235f8af1335f063977e62d9d06223cf2f954d2e891b91d6`
- `firmware/corese/sdkconfig.live.defaults`
  `ee95d79f4d98b440976c3a010062f20ce81ed1f63d6049241f5eba5cd5a165da`
- `firmware/hv4/CMakeLists.txt`
  `b7fa65cc900453fc1e3c532b1fb4aa1927e9b19f93be54a044f9b48bbf0d6bcf`
- `firmware/n30/sdkconfig.defaults`
  `f8d51049069a54012c5feb91efd75938ff0a2fe994a9ad65bb4100a75e2a72c6`
- `firmware/ss3/sdkconfig.ss3.defaults`
  `8149f255c30077ebb9139ba7a1d13107570bfe3884a0325c9570db237f6a539d`
- `firmware/twatch/sdkconfig.defaults`
  `b9a56113d2730ac78330172d73b4f94b631e8ed20ce4b435b9a08f18ab5741f1`
