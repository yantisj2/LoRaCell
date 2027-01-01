# Bluetooth client hotspots

[Simulator](../simulator.md) · [Network configuration](configuration.md) · [Virtual clients](virtual-clients.md) · [Paired runs](hotspot.csv)

One LoRaCell client radio can carry several nearby Bluetooth Low Energy (BLE) clients. Each client keeps its own network address, credentials and receipts. The tower schedules the radio once and checks each guest separately. All messages pass through the tower, including messages between two hotspots in the same cell.

**Prototype status.** The C scheduler, tower admission checks and a BLE client transport run in offline tests. The GATT service links for ESP32-S3. Physical pairing, signed radio admission, airtime under concurrent cell load and on-device power consumption still need testing. No shipping firmware profile enables this service.

## Operator policy

Hotspots default to **off**. Add one line under the existing router stanza on the directory owner. Apply it to both holders when the network has a standby.

```text
router loracell 5/34
  hotspot-limit 4
```

The limit applies to guests **per authorized radio**. Existing clients and both gateway radios still count toward the directory limit. Omit the line to turn hotspots off. The offline configuration reader accepts 1–8, rejects inconsistent directory copies and encodes the option in two bytes. The separate `feature gateway` serves MeshCore or Meshtastic compatibility.

Start with **four guests per radio** on SF7 or SF9. Try **two on busy SF10 links**. Eight is a scheduling stress case. The ESP32-S3 build probe configures four BLE connections. These limits are planning inputs, subject to actual link, connection and airtime budgets.

1. An enrolled radio requests service. The operator authorizes the radio and sets a maximum, site, expiry and fresh generation. A lower local cap is fine. Pairing alone grants no network access.
2. Each paired application sends its own protected proof. This study uses the existing 48-byte request and 48-byte response for invited or returning users. New anonymous claims are outside this profile. Keep long-term secrets on the endpoint.
3. The tower verifies the guest against the home directory, including the normal network-wide uniqueness and capacity rules. The gateway binds an approved address to a live connection. A guest cannot choose its sending address in the BLE header.
4. Disconnect, unsubscribe, loss of BLE authentication or lease expiry clears the guest. On radio shutdown, revocation, site change or stack reset, stop forwarding and clear the gateway. Require a fresh permit and guest admissions on return.

## Results in one cell

Two client radios share one half-duplex tower. Four senders each generate 60 DMs and 24 sensor reports per hour. The four recipients on the other hotspot return application receipts. Each row combines eight matched one-hour workloads, **240 DMs and 96 reports per hour**. All eight guests joined by 27 seconds in these runs.

| Link | Delivered in 10 s, single record | Delivered in 10 s, batched | Confirmed in 180 s, batched | Reports at tower, batched |
| --- | ---: | ---: | ---: | ---: |
| SF7 | 79.58% | 94.53% | 1,920 / 1,920 | 768 / 768 |
| SF9 | 79.58% | 94.06% | 1,920 / 1,920 | 768 / 768 |
| SF10 | 79.58% | 80.83% | 1,920 / 1,920 | 768 / 768 |

At SF7, mean combined LoRa transmit time fell from 55.92 to 52.68 seconds per run. Occupied time including guards fell from 104.83 to 96.42 seconds. During a separate 30-second outage experiment at the same load, each SF still returned all 1,920 receipts. SF7 delivered 93.70% within ten seconds. A clean sample does not establish a service guarantee.

### Where the limit appears

At 120 DMs and 24 reports per source per hour, the following results use narrower turns on the faster links. A turn includes the 30 ms guard.

| Link | Guests per radio | Turn | DMs/h | In 10 s | Confirmed | Reports at tower |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SF7 | 4 | 120 ms | 480 | 92.03% | 3,840 / 3,840 | 768 / 768 |
| SF9 | 4 | 240 ms | 480 | 88.59% | 3,840 / 3,840 | 768 / 768 |
| SF10 | 4 | 300 ms | 480 | 40.13% | 3,819 / 3,840 | 765 / 768 |
| SF10 | 4 | 360 ms | 480 | 53.02% | 3,834 / 3,840 | 765 / 768 |
| SF10 | 2 | 280 ms | 240 | 81.30% | 1,920 / 1,920 | 383 / 384 |

At SF10, a 300 ms turn holds 84 bytes. A single DM needs 77 including overhead. At 360 ms, a report fits beside a DM, but a second DM still does not fit. Even the wider four-guest case reached only 99.84% confirmation. With two guests and shorter turns one report hit a full sender queue. Keep that failure in planning.

### What the model counts

- A five-second period allows one uplink and one downlink for each radio. The 300 ms case can reserve up to 24% of the cell calendar. Only transmissions actually attempted consume modeled radio time. No empty per-guest keepalives are sent after admission.
- Identical arrival times and loss draws compare one record per turn with as many as fit. Every physical LoRa packet has 4% independent loss, shared by all its records. The BLE model uses a 1% failure draw per client and direction per period. The outage starts halfway through the offered hour. The model omits other cell users, correlated fading outside that outage, BLE discovery and pairing delays, and radio coexistence.
- Each run has a 60-second startup, an offered hour and 180 seconds of drain. Delivery uses a two-second allowance after the period starts for the four turns and local transfer. A DM confirms only when the recipient's receipt reaches the originating application before expiry. A sensor counts at tower reception. An ATT response or tower custody ACK cannot confirm a DM.
- Each application can wait with four records. The C gateway holds one pending uplink per guest. The tower model has 192 pending downlink entries. Overflow, expiry and unreturned receipts count against eligible demand. The CSV separates offered and eligible work, policy and fit denials, joins and completed traffic. In the gated trial, four out of eight guests per side were refused.
- This is an isolated access experiment. The simulator substitutes verified inputs for cryptographic checks and models the outer ACK bitmap, return path and queues. It does not run a full regional controller, sign real grants or reproduce a busy site's competing traffic.

## Reproduce the study

Use Python 3.11 and a C11 compiler from the repository root. The first run explicitly enables hotspots in the model. Without `--allow` or an enabled twin, it emits zero hotspot radio traffic.

```sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/hotspot.XXXXXXXX)
python3.11 -B tools/simulate.py hotspot "$out/mixed.csv" --allow --cap 4 \
  --clients 4 --sf 7 9 10 --seeds 61305 61319 61330 61342 61343 61353 61356 61359
python3.11 -B tools/loracell_hotspot_sweep.py "$out/hotspot.csv"
python3.11 -B tools/test_loracell_hotspot.py
```

Optional C memory checks with Clang and the same temporary output directory run 200,000 scheduler steps and exercise malformed tower inputs.

```sh
clang -std=c11 -g -O1 -fsanitize=address,undefined -fno-sanitize-recover=all \
  -Itools/loracell_r2 tools/loracell_r2/tests/hotspot_walk.c \
  tools/loracell_r2/virtual.c tools/loracell_r2/hotspot.c -o "$out/hotspot_walk"
"$out/hotspot_walk"
```

For an existing [digital twin](digital-twin.md), replace `--allow` with `--twin plan.json --access solo`, substituting the selected access board name. The model reads its site, network, interface state and directory policy. A local cap can only lower the directory limit. The traffic fixture assumes two already enrolled gateways and no other residents. Choose the SF and calendar separately.

The [sweep](../../tools/loracell_hotspot_sweep.py) generates [562 trials](hotspot.csv) across 281 matched pairs. It records host ABI sizes, which can vary by platform. The single denied pair uses seed 61305. Other cases use all eight seeds above. Data © 2027 Jonathan Yantis, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Integration notes

The [gateway and tower API](../../tools/loracell_r2/hotspot.h) requires a single serialized owner. Provision a zeroed tower table per authenticated radio permit. Set `hs_gate_policy` on the tower and call `hs_permit` only after verifying the decision at the radio. Bind both to the authenticated gateway, home network and current boot context. Use local monotonic deadlines. On revocation advance the generation with a zero cap on the tower and call `hs_stop` locally. Release individual tower bindings with `hs_gate_drop` on trusted disconnect notice or let the lease expire.

The [scheduler](../../tools/loracell_r2/hotspot.c) uses the virtual client's ready bitmap and round-robin cursor. It alternates admission and traffic under contention, sends at most one join per uplink and skips idle connections. Admission expires after 60 seconds. Data stays in one mailbox until custody, disconnect or expiry, at most 180 seconds. The caller must preserve the original application's deadline. Retries reuse the same token. No heap allocation occurs in the scheduler.

- Only call `hs_pack` inside a radio grant. Deduct the modeled 24-byte protected envelope from the available bytes first. The complete frame is capped at 216 bytes. Each record adds five bytes for kind and slot, session and sequence. Both counters use 16-bit network order. Sequence zero is reserved for admission.
- Authenticate the outer frame, then use `hs_unpack` on the complete uplink. Verify each sealed record and its identity before `hs_gate_check`. Preview with `commit=0`, then commit only after accepting custody. A repeated token can be acknowledged again without forwarding twice. Bind feedback to the exact authenticated frame and record. Use `hs_finish` after verified feedback and `hs_route` before delivery. Synthetic virtual client handles confer no authority.
- The ESP32-S3 link probe measured 628 bytes for the gateway, including eight seats and mailboxes. The tower table used 108 bytes per permitted hotspot on the host. These figures exclude the Bluetooth stack, connection buffers, credentials, application queues, controller and radio driver.

### BLE transport

The [ESP-IDF NimBLE adapter](../../tools/loracell_r2/hotspot_ble.c) registers service `9a059dc3-674e-45fa-a1b8-f0ada6319e20`. Its frame characteristic ends in `21` and status ends in `22`. Require an encrypted, authenticated connection with a 16-byte key and ATT MTU of at least 52. Status is a private one-byte read with values closed (0), available (1), joining (2), ready (3) or busy (4).

Subscribe to directed indications before writing with response. The first byte selects join (1), DM (2), report (3) or receipt (4). A report carries 24 protected bytes. The other records carry 48. The host application manages pairing, advertising, grant verification and indication completion. Register after host initialization and before sync. Forward GAP events to `hs_ble_event` and call `hs_ble_reset` on stack reset. Retry busy indications only while their recipient binding remains valid.

The [reference client](../../tools/loracell_hotspot_client.py) accepts a connected [Bleak client](https://bleak.readthedocs.io/en/stable/api/client.html). Supply a proof and a verifier bound to the pending transaction and network. Verify message contents and receipt binding in the application.

```python
from loracell_hotspot_client import connect, DATA

async with connect(paired_client, proof, verify_grant) as link:
    await link.send(DATA, sealed_dm)
    kind, body = await link.receive(timeout=180)
```

To repeat the compile-only probe, activate ESP-IDF and run `python tools/loracell_hotspot_probe.py`. The test linked with ESP-IDF 6.0.2. It never initiates pairing, flashes a board or transmits. See the [ESP-IDF NimBLE host](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/bluetooth/nimble/index.html) and [GATT server API](https://mynewt.apache.org/latest/network/ble_hs/ble_gatts.html).
