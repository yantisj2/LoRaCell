# QK Cell v1 comparison baseline

Frozen 2026-12-29 · Offline model · Jonathan Yantis · MIT · Generated data CC BY 4.0

**QK Cell v1 means the `packed` candidate of the [implementation study](qk-simplify.md).** Compare future proposals against the [frozen rows](qk-cell-v1.csv) and [source checksums](qk-cell-v1.sha256). The simulator's `reference` switch denotes an earlier unbounded implementation. The older 64-client sensor experiment is separate. This freeze covers a simulation profile and its design assumptions. It confers no wire-format, firmware, timing, RF or deployment approval.

## Fixed configuration

- Six short-range cells, twelve medium-range IP cores and six long-range relays. Six MR–LR–SR branches and six standalone MR hubs. Independent PPS at every tower. Two-radio extensions use 8,000 application B/s BLE and 28 ms staging. IP latency is 100 ms in the model. Trunk erasure is 5%. The model uses a 1,800 s/h site TX budget and a 400 ms burst ceiling. QK timing, client TX and BLE have separate ledgers.
- Use [the mixed occupancy plan](qk-cell-load.md) including three-minute telemetry, multicast, priority chat, 96 / 48 / 24 resident seats, 112 / 56 / 28 with visitors and 128 / 64 / 32 layout limits. Feedback-based admission warnings are observational. The six scenarios fix the admitted population in advance. Link margins have zero added gain.
- Use [the focused slot plan](qk-slots.md), four timing templates, 18 ten-second beats, 30 ms data guards, 90 ms grant guards and three SR chat windows. Use [30-second standby and 90/180-second activity](qk-standby.md), a separate 40-second lease, eight recent peers, one-byte paging and the existing gap repair rules.
- Use signed current grants every beat and a full schedule every 60 seconds. Name shared winners using packed 7 / 6 / 5-bit seat IDs. Drop only the oldest private address history if needed. Keep [four relay custody ACK opportunities](qk-control.md). A fresh verified grant, valid admission and valid timing remain necessary for timed TX. Preserve keyed hopping and the existing protected envelope assumptions. This model prices packet sizes. It does not execute a complete wire protocol, credential workflow or lost-uplink-ACK exchange.

## Fixed workloads

| Case | Clients per SR / MR / LR | Private offers per tower-hour | Participant pool | Weak-client consecutive missed grants every 30 min | Seeds |
|---|---|---|---|---:|---:|
| resident | 96 / 48 / 24 | 1,152 / 96 / 36 | All | 6 | 8 |
| busy | 96 / 48 / 24 | 1,728 / 144 / 54 | All | 6 | 8 |
| few | 96 / 48 / 24 | 1,152 / 96 / 36 | 4 / 48 / 24 | 6 | 8 |
| visitors | 112 / 56 / 28 | 1,344 / 112 / 42 | All | 12 | 4 |
| edge | 96 / 48 / 24 | 1,152 / 96 / 36 | 96 / 8 / 3 | 12 | 4 |
| uniform | 96 / 48 / 24 | 576 / 288 / 144 | All | 12 | 4 |

All three roles load simultaneously. The six-post conversations are open-loop. Messages are generated even if the preceding post was missed. Locality targets are 90 / 50 / 10%. Each run spans 17:00–21:00. Private latency and expiry score offers born during 18:00–20:00 with one hour to finish. Hourly throughput counts first decodes during that interval, including earlier offers. Sensor and multicast results cover the full four hours. The CSV repeats network counters on the three role rows. Count them once. Its `service_matches` field is blank because this export runs v1 alone.

Across 36 runs the checks are 667,408 / 670,935 private first decodes by expiry, 3,731,735 / 3,801,600 core readings and 3,148,535 / 3,172,001 regional listener receptions. None of these rates measures a sender-verified end-to-end receipt. The comparison must preserve the original denominators and report new receipt experiments separately.

## Reproduce

From the frozen source root with Python 3 and a POSIX shell, verify the checksums before starting. The original comparison was replayed using Python 3.9.6. Use a temporary output directory. The final command normalizes CSV line endings and removes the repeated header.

```sh
shasum -a 256 -c docs/qk-cell-v1.sha256
out=$(mktemp -d)
python3 -B tools/qk_simplify.py --variants packed --work resident busy few --seeds 1710 1711 83171 83172 1953 2492 3781 9440 > "$out/primary.csv"
python3 -B tools/qk_simplify.py --variants packed --work visitors edge uniform --burst 12 > "$out/stress.csv"
awk 'FNR>1 || NR==1 {sub(/\r$/,""); print}' "$out/primary.csv" "$out/stress.csv" | cmp - docs/qk-cell-v1.csv
```

For the local comparison archive, add `--read runs` to each Python invocation to replay the saved per-seed outputs. The archive also includes a separate checksum list for the run files. Checksums establish identity only. Keep reviews and candidate changes outside this baseline.
