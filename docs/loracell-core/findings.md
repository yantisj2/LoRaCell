# LoRaCell 2G (TDMA) · Operating an independent network

[Commented startup configs](configuration.md) · [Digital twin and OTA budget](digital-twin.md) · [Reproduce the study](#reproduce-the-study)

**Keep one directory writer and one durable standby.** Pick two authorized node IDs explicitly. Prefer independent power and sites linked by a reliable, lightly used hop in both directions. The faster alternative is a second board on tower Wi-Fi. A fire or outage at that site can take both copies. A single-board starter network accepts that risk until a second board is available.

This is an offline design review. The packet experiments, storage estimates, synthetic failure tests and replays have different scopes. No device was provisioned or tested.

## What an operator would keep

| Location | Durable | Rebuild after a restart |
|---|---|---|
| Every board | Device identity in protected storage, config banks, operator trust references, accepted version and replay floor | Live neighbors, next hops, deadlines, queues and duplicate cache under fresh sessions |
| Serving radio | Local authorized roster and revocation generation, installed plan reference | Current attachments, short aliases, temporary slots and visitor location |
| Directory pair only | Home IDs, ownership generation, sealed proof material, grants, revocations and journal cursor | Lookup cache and visiting routes |
| Border only | Signed service policy, trust references, approved prefixes, deny entries and policy floor | Active peer sessions and reachability |
| Gateway | Authorized contact references, approved mapping and service epoch | Pending tickets. Advance epoch before reuse if ticket state was lost. |
| Operator offline | Recovery authority, latest trusted minimum versions, revocations and a protected backup | Replacement board bindings |

The directory authorizes changes. It stays outside ordinary forwarding. Towers continue serving valid cached sessions while a copy is down, subject to expiry and revocation. Require fresh authenticated admission after a restart or context change. A 30-day renewal need not rewrite the ownership record. Neither a handoff nor a change of RSSI belongs in the journal.

### Failure and replacement

1. On a permanent new claim, validate proof and append a versioned record to both copies. Return the durable grant only after the standby confirms storage. Reconcile a lost reply by claim ID and fresh proof. Refuse conflicting ownership. Apply revocations locally immediately and restrict service wherever freshness is uncertain.
2. When a standby returns, compare signed generations and replay missing records. For a longer gap, restore a sealed snapshot to the inactive bank, apply subsequent deltas and verify the final generation before enabling the copy. Freeze changes that need replication until redundancy returns. A powered-off standby is a snapshot. It cannot acknowledge new grants.
3. A partition cannot distinguish writer failure from isolation. Avoid an election on timeout. Physically fence the former writer, verify a complete current copy and the revocation floor, then authorize promotion with a higher operator epoch. This is a manual decision. The [etcd quorum FAQ](https://etcd.io/docs/v3.5/faq/) describes the related two-member majority limitation.
4. Bind a replacement to its own credentials, give it the approved config and seed the directory from the survivor. An ordinary board needs no copy of that database. Block peering until the replacement border has current signed policy. Rebuild paths from authenticated neighbors. Expect loss of volatile work during an outage.
5. If both directories are lost, restore a protected archive plus verified later changes. When continuity cannot be established, block old claims and re-enroll under a new authority epoch. A config file alone cannot reconstruct client credentials or safely release old IDs.

The storage experiment charges a 96-byte portable sealed record inside a 128-byte local slot. Its contents are opaque. Keep recovery keys outside the card and config. Require board-specific protection for local secrets, authenticated replication, independent recovery authority and authenticated boot. See [Espressif security guidance](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/security/security.html). Encryption, key recovery, atomic writes and brownout behavior still need implementation and fault testing. [ESP-IDF storage notes](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/storage/nvs_flash.html) discuss interrupted writes and weak power.

## Storage per directory holder

A network with a configured limit above **1,024 registrations requires SD on both holders**. This also applies to a board with a built-in card reader. A missing, stale or unreadable card blocks that role. Ordinary access and backhaul boards need no card. Retained revocations consume space. Registration capacity is independent of simultaneous RF service.

| Configured limit | Medium | Radio holder internal flash | IP-only holder internal flash | SD per holder |
|---:|---|---:|---:|---:|
| 352 | Flash | 256 KiB | 248 KiB | — |
| 1,024 | Flash | 424 KiB | 416 KiB | — |
| 1,025 | SD | 32 KiB | 24 KiB | 400 KiB |
| 2,048 | SD | 32 KiB | 24 KiB | 648 KiB |
| 8,192 | SD | 32 KiB | 24 KiB | 2,184 KiB |
| 32,767 | SD | 32 KiB | 24 KiB | 8,328 KiB |

[Media dimensions](media.csv) count two banks, each with one 4 KiB header, full 128-byte rows rounded to pages and a 64 KiB journal. The table includes the conservative 16 KiB config reserve and 8 KiB version reserve, plus 8 KiB for one serving roster. The [binary option](digital-twin.md) would reduce all internal totals by 8 KiB. The table excludes app images, the system allocation, filesystem overhead and the contingency. [Role sizing](layout.csv) also shows a flash-only counterfactual above 1,024. Those larger flash layouts are ineligible. A dedicated border with space for 64, 511 or 766 policy records uses 48, 160 or 224 KiB including its conservative config and version reserve. This is storage sizing, independent of the example limit of eight active neighbors.

The model uses the 16 MB flash and 2 MB PSRAM [Heltec V4](https://wiki.heltec.org/docs/devices/open-source-hardware/esp32-series/lora-32/wifi-lora-32-v4/) profile. For SD the lookup allocation is fixed at 80 KiB of PSRAM for a 16-bit slot index, 128 warm handles and two work pages. The full R2 budget leaves about 901 KiB of PSRAM and **97 KiB internal RAM before driver costs** after a 1 KiB internal allowance. There is only 1 KiB above the 96 KiB target. Do not assume an SD-equipped radio meets that target until measured. A dedicated Wi-Fi controller isolates the card driver from the radio.

[Host controller checks](lookup.csv) used 8,192 registrations, four runs, a serialized local request and response, three attempts per direction, 3 ms per attempt and 0.1% loss. With a synthetic 20 ms card read and 500 ms Wi-Fi buffer retention, all 14,400 proof checks at one per second completed within ten seconds. Worst run p95 was 26 ms. A 352-client restart took up to 70.93 seconds to clear, versus 9.16 seconds with immediate release. At five checks per second only 28,222 of 72,000 finished within ten seconds under retention. The caller holds the backlog in this experiment. Cache valid bindings at the radio.

[Journal model](wear.csv) estimates 43 maximum bank erases in five years at 24 changes per day versus 30,840 if 24 clients also persist every two-minute move. This counts modeled bank rotation, without filesystem write amplification or card wear leveling. [Fault cases](crashes.csv) include 2,051 interruption or completion cases through compaction of 2,048 rows, divergent and stale images, lost replies and promotion gates. They are logical tests.

## Network and backhaul results

### Two busy sites

Each [venue run](venues.csv) used 96 clients per site, a target of 4,800 DMs per site per hour, 70% local demand, a 9% link erasure setting, 20 sensor readings per client per hour, priority messages, alarms and multicast. Four paired seeds each ran four hours with the middle two scored. Every layout saw 77,622 planned DM turns across eight scored hours. Confirmation means the receipt reached the sender within one hour of the conversation opener. Blocked replies count against the total.

| Plan | Access + link radios per site | Pairs per link per beat | Confirmed DMs | Confirmed/h | Local delivery ≤10 s | Group reach ≤60 s | Sensor delivery |
|---|---:|---:|---:|---:|---:|---:|---:|
| dedicated | 1 + 1 | 1 | 16,747 (21.58%) | 2,093 | 2.20% | 1.88% | 86.04% |
| double | 2 + 1 | 1 | 50,933 (65.62%) | 6,367 | 25.44% | 16.93% | 93.98% |
| dense | 4 + 1 | 1 | 58,374 (75.20%) | 7,297 | 67.59% | 46.52% | 99.15% |
| fast | 4 + 1 | 3 | 77,305 (99.59%) | 9,663 | 61.13% | 58.20% | 99.03% |
| parallel | 4 + 3 | 1 | 77,259 (99.53%) | 9,657 | 60.17% | 69.67% | 98.99% |
| maximum | 4 + 4 | 1 | 77,333 (99.63%) | 9,667 | 59.60% | 88.84% | 98.93% |

Compare `dense` and `fast` first. The same boards gained 18,931 receipts by scheduling more turns, at a cost to local latency and 36 fewer sensor readings out of 30,720. Both delivered 128/128 alarms. Four dedicated links at each end helped timely group reach most. This is one busy workload. It establishes neither maximum throughput nor an RF guarantee. The earlier [radio study](../loracell-radio-scaling.md) used a different seed population.

### Directory replication

The [native calendars](native.csv) came from the existing 24-site, 28-radio R2 outage fixture with 192 records and five TX and six RX buffers. Each of 16 seeds contributed two scored hours. Native counts matched the existing [outage evidence](../loracell-outage-seeds.csv) for `home4 / ten / hybrid`. Across runs, 223,343 of 223,788 ordinary turns were confirmed, 222,462 of 225,280 readings arrived, 6,142 of 6,144 alarms landed and 20,569 of 20,580 listener opportunities succeeded. These are the baseline outcomes.

The following independent replays use previously unused appointments. They do not rerun interference, power, CPU or queue contention after injecting management traffic. Do not add their budgets together or infer a field guarantee. Link names use zero-based site indexes. Link 23 is relatively free, 01 busy, 03 interrupted and 012 two hops. They stand in for authorized links inside one operator's trust boundary. No directory is exported to an outside peer. Replays repeat each two-hour trace for long repairs.

| Rows to restore | Local Wi-Fi | Link 23 | Link 01 |
|---:|---:|---:|---:|
| 1,024 | 12.8 min | 4.23 h | 15.27 h |
| 8,192 | 1.72 h | 34.08 h | 5.29 days |
| 32,767 | 6.93 h | 5.67 days | 21.28 days |

[Median restore times](reseeds.csv) include opening and final records. Seed large cards locally before installation. The Wi-Fi model allows one batch of up to four client rows per observed quiet second, including a 500 ms buffer hold. This deliberately limits repair traffic. The RF model allows one SF9 packet per direction per ten seconds in unused slots, 3% independent loss, 40 ms durable write allowance and an eight-row receipt bitmap. A client row uses 258.304 ms of RF and its return bitmap 129.280 ms. At 2,048 rows on link 23, batching cut the median from 12.74 to 8.43 hours. At 15% loss it rose to 15.93 hours. See [752 repair trials](repairs.csv) and [summary](summary.csv).

[Live changes](edit-summary.csv) have a different cost. Link 23 used a median 9.82 RF seconds per day at 24 edits. The median of the per-run typical completion times was 5.73 seconds, versus 50.12 seconds on 01. In a simultaneous 500-change event, the median number committed in 105 minutes was 500 on Wi-Fi, 281 on 23 and 94 on 01. Rate-limit new claims, preserve valid sessions and show a pending state. [All 240 change trials](edits.csv) include a request during the outage.

### Border failover

The [policy tests](policies.csv) require a direct authorized peer, intersect permissions and deny transit, group and sensor export by default. They test the two gateway adapters and three dial scopes separately. The [configuration checks](plans.csv) cover declared slots, matching endpoints and replica reachability. Three generated regional inventories are checked against the existing graph and radio count. Only the six venue plans above were used for fresh end-to-end packet runs.

The [border replay](borders.csv) starts with cached trust material and four scheduled control frames per successful exchange. It repeats failed rounds after 30 seconds, backing off five minutes after four. During the 15-minute cut a current second border supplied 1,344 of 1,440 ten-second checks after a 60-second detection hold. One border or a stale alternate supplied zero. The dual case used a mean 1.713 RF seconds for initial handshakes and primary reconnection over two hours. Mean primary reconnect was 38.17 seconds, worst 108.12. These are eligible route opportunities. Authentication cost, discovery, arbitrary policy propagation and DM success over that route were not measured.

## Reproduce the study

Use the repository root, Python 3.11, a host C compiler and Node.js. Each command writes new outputs. Keep assertions enabled. The [operator guide](configuration.md) describes the plans and the [twin guide](digital-twin.md) explains the separate image and tower-report budgets.

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/core.XXXXXXXX)
python3.11 -B tools/loracell_core_trace.py "$out/trace" --workers 4
python3.11 -B tools/loracell_core_sync.py "$out/trace" "$out/results"
python3.11 -B tools/loracell_core_media.py "$out/trace" "$out/media"
python3.11 -B tools/loracell_border_plan.py --extract "$out/text" \
  --traces "$out/trace" --output "$out/checks"
python3.11 -B tools/loracell_config_venues.py "$out/venues.csv"
python3.11 -B tools/loracell_config_binary.py "$out/binary"
python3.11 -B tools/loracell_config_push.py "$out/trace" "$out/binary/images.csv" "$out/push.csv"
python3.11 -B tools/loracell_tower_reports.py "$out/trace" "$out/telemetry.csv"
python3.11 -B tools/test_loracell_config.py
python3.11 -B tools/test_loracell_core_sync.py
~~~

© 2026 Jonathan Yantis. Text and code MIT. Original simulation tables CC BY 4.0.
