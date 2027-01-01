# LoRaCell 2G (TDMA) · Core memory requirements

QK-TDMA design estimate and offline replay by Jonathan Yantis. The unit of
account is **one Heltec V4 board**. The primary owns one access scheduler,
the home directory, regional forwarding, custody queues and receipts. A
second board on the same local Wi-Fi link stages extra LoRa backhaul turns.
Each has independent PPS, memory and firmware. No WAN service is assumed.

For an initial implementation, budget **2,048 registered home clients, 32
routed cells including this one, 64 networks including our own and at most
eight direct LoRa neighbors**. This leaves 49.3% of PSRAM unallocated under
the assumptions below. Expanding to all 511 remote prefixes adds only 35 KiB.
Use the same few physical next hops for many destinations. Keep foreign
client directories at home.

**Start traffic trials at the existing six-cell scale per operator.**
The [regional trials](loracell-routes.md) cover four operators, 24 cells,
28 boards, 416 residents and varying visitor admissions. Each operator has
104 residents. The primary in the ring serves five spokes and two other
hubs. The fully connected comparison adds one more direct hub. A 32-cell
network would need other forwarding sites. Its RF capacity has not been
tested. A memory allocation gives no additional airtime.

[Calculator](../tools/loracell_memory.py) · [Byte budgets](loracell-memory.csv)
· [Replay observer](../tools/loracell_memory_probe.py) · [Hub observations](loracell-memory-peaks.csv)

## Addresses and simultaneous service

The [identity proposal](loracell-peering.md) gives each network 15 bits for
home client numbers, with zero reserved. The nine-bit prefix includes the
local operator. **512 × 32,767 = 16,776,704 distinct home identities** in
one coordinated region. An eight-bit cell ID gives up to 256 logical cells
per operator, or 131,072 per region. A cell-local alias changes on handoff.
Neither a new cell nor a second radio multiplies the home address space.

| Quantity | What consumes it |
|---|---|
| Home directory entry | One registered local identity, including when asleep or roaming away |
| Foreign binding | One visiting client currently served in this network, with a generation and expiry |
| Serving seat | A resident or admitted visitor at this cell, including sleeping clients |
| Route | One other local cell or one remote network |
| Direct link | A scheduled neighbor with its own outgoing queue and custody windows |

The [occupancy plan](qk-cell-load.md) allocates 96 + 16 resident and visitor
seats per SR cell, 48 + 8 per MR and 24 + 4 per LR. Thus the six-cell layout
with one MR and five SRs has **528 planned resident seats and 88 possible
visiting seats**. This is a scheduling envelope. In the busy routing study
only four quiet SRs per host accepted visitors. At two guests each, 24
visitors were admitted across three hosts. They obtained 9,206 confirmations
on 9,216 offered DMs during the ring-cut comparison. Residents and guests
both exceeded 99% in 13 of 16 runs. A busy operator can exhaust its radio
turns long before its directory fills.

## Board limits and internal RAM

[Heltec specifies the ESP32-S3R2, 2 MB PSRAM and 16 MB flash](https://wiki.heltec.org/docs/devices/open-source-hardware/esp32-series/lora-32/wifi-lora-32-v4/).
[Espressif specifies 512 KB of internal SRAM](https://documentation.espressif.com/esp32-s3_datasheet_en.pdf).
This model uses binary units. Code, data and reserved space share internal
SRAM. [ESP-IDF's external RAM restrictions](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-guides/external-ram.html)
matter for cache-off execution, DMA descriptors and stacks.

The following are **engineering allowances** for a replacement image.
They are neither a linker map nor measurements of free heap. Require at
least 96 KiB internal, 40% PSRAM and 25% flash uncommitted in the estimate.
These thresholds are planning choices. The calculator checks each separately.

| Internal allocation per board | KiB |
|---|---:|
| Cache and system reservations | 64 |
| IRAM, vectors and interrupt code | 112 |
| Internal static data and BSS | 64 |
| OS, application and driver task stacks | 56 |
| Bounded Wi-Fi and IP runtime buffers | 64 |
| SX1262, PPS, GNSS, DMA and active schedule | 24 |
| Active key slots and cryptographic workspace | 16 |
| Diagnostics and display | 8 |
| **Total with on-site Wi-Fi** | **408** |
| **Remaining from 512** | **104** |
| Optional BLE runtime and extra tasks | +48 |
| **Remaining with BLE** | **56** |

Internal RAM is the most uncertain part. The estimate requires small
internal data sections, external bulk buffers and bounded Wi-Fi allocations.
[ESP-IDF documents the Wi-Fi buffer sizes and copies](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-guides/wifi.html).
For scale, ten 1,600-byte receive and sixteen 1,600-byte transmit buffers
alone take 40.6 KiB. Just 32 KiB of extra driver or stack use brings the
104 KiB remainder to 72 KiB. BLE is an option to measure on the proposed
image. Its incremental cost is provisional. No existing features were
removed or firmware builds prepared for this study.

## What grows with the network?

The model assumes fixed arrays with integer indexes, a sparse home
directory and a single authoritative copy of each queue. A stored message
costs 80 bytes, allowing 48 for one sealed object and 32 for the ID,
expiry, destination, flags and queue links. A group references a shared
membership table. A larger wire object or a per-recipient list costs more.

| Primary PSRAM allocation | Sizing assumption | KiB at the initial budget |
|---|---|---:|
| Bulk data and runtime | Moved BSS, libraries, logs and work buffers | 160 |
| Local Wi-Fi application queues | Separate from internal driver allocations | 32 |
| Group and sensor state | Subscriptions, batch storage and local collector staging | 32 |
| Admission and handoff | Bounded join, renewal and rebind work | 16 |
| Indexes and slack | Timers, pool metadata and alignment | 32 |
| Current cell | 128 × 192 B for active leases, alias, grant, link estimates and replay state | 24 |
| Foreign bindings | 128 × 128 B across the home service area | 16 |
| Ready, deferred and fallback downlinks | 2,048 × 80 B across all three queues | 160 |
| Gap feedback | 256 × 80 B | 20 |
| Outstanding DM recovery | 192 × 96 B with one reusable timer per entry | 18 |
| Optional repeats | 128 × 80 B, charged even when they share payload | 10 |
| Endpoint proofs | 512 × 80 B | 40 |
| Border duplicates | 4,096 × 32 B plus 8,192 two-byte hash indexes | 144 |
| **Fixed subtotal** | One access cell at this primary | **704** |
| Home registry | 2,048 × 64 B | 128 |
| Local and remote routes | 31 × 8 B plus 63 × 16 B including backup choices | 1.23 |
| Cell state and peer policy | 32 × 64 B plus 63 × 64 B | 5.94 |
| Outgoing queues | Eight neighbors × 256 × 80 B | 160 |
| Custody, RX staging and link metadata | Eight neighbors × 5 KiB | 40 |
| **Total** | **1,064,104 bytes** | **1,039.16** |
| **Remaining** | **2 MiB installed** | **1,008.84** |

A home row allows 16 B for ID, credential handle and generation, 16 B
for current location and expiry, 16 B for sequence tracking and 16 B for
policy, timestamps and indexing. Store only handles in external tables.
The internal key budget allows 128 active slots of 64 B and 8 KiB of
scratch space. The largest serving plan has 112 seats, leaving room for
eight direct neighbors and eight transient operations. Queue excess joins.
Keep trust material separate from discovered network selection. A context
change requires fresh authenticated admission. Credential size, authenticated
record encoding, key lifetimes and restart behavior need implementation review.

For each direct neighbor allocate eight TX and eight RX frame slots of
256 bytes each, plus 1 KiB for link state. This covers the existing
216-byte packed parcel and link bookkeeping. Add one 256-object queue
shared by traffic classes, with the [current sensor cutoff](../tools/qk_star.py)
at 248. Each **direct** neighbor therefore costs **25 KiB**. Another
**routed** prefix uses **80 bytes** including policy and another routed
cell uses **72 bytes** including state. A full 255 local and 511 remote
forwarding table alone is 10,216 bytes. This assumes aggregate routes,
bounded policy per network and no per-source/destination policy matrix.

The helper board budgets the same 408 KiB internal, 160 KiB bulk, 32 KiB
site queues and up to eight 5 KiB link staging areas, giving **232 KiB
PSRAM**. The primary keeps custody through lost local transfers. This
assumes a frame worker, with no independent directory, failover replica or
second client cell. Neither board can allocate from the other's memory.

## Scaling and sensitivity

| Scenario | Cells | Home records | Networks incl. self | Direct links | Primary PSRAM used | PSRAM left |
|---|---:|---:|---:|---:|---:|---:|
| Ring with a 256-entry registry | 6 | 256 | 4 | 7 | 896 KiB | 56.3% |
| Initial budget | 32 | 2,048 | 64 | 8 | 1,039 KiB | 49.3% |
| Full prefix space | 32 | 2,048 | 512 | 8 | 1,074 KiB | 47.6% |
| Expanded directory | 64 | 4,096 | 512 | 8 | 1,204 KiB | 41.2% |
| All route IDs | 256 | 4,096 | 512 | 8 | 1,218 KiB | 40.5% |
| Expanded with 16 B more per message | 64 | 4,096 | 512 | 8 | 1,285 KiB | 37.2% |
| Flat star, 31 spokes and two peers | 32 | 2,048 | 64 | 33 | 1,664 KiB | 18.7% |
| Every home ID resident in RAM | 256 | 32,767 | 512 | 8 | 3,010 KiB | Short by 962 KiB |

The flat star also exceeds the eight-link design and active key allowance.
Its cost is an illustration of queue growth only. The expanded directory
barely meets the reserve. Keep 2,048 as the first engineering target until
the record layout is known. The 32,767-entry directory alone costs 2,097,088
bytes. Full registration would require dividing directory ownership or using
an indexed cold store with a bounded working set. No such change is modeled.

## Flash and recovery

For planning, allow two independently replaceable banks with 128 bytes
per home credential, cell and network, rounding each bank to 4 KiB. Include
the version, protected record, revocation and generation metadata in that
allowance. At 2,048 home clients, 32 cells and 64 networks this costs
**536 KiB** total. In addition, reserve two 2.5 MiB application slots,
1 MiB for system partitions, configuration and logs, and 1 MiB for a
bounded recovery journal. The total is **7,704 KiB** per primary, leaving
8,680 KiB. The helper with two 4 KiB local configuration banks uses
7,176 KiB under the same allowances.

This is a prospective storage requirement. The [existing HV4 partition
table](../firmware/common/provisioning/esp/hv4.csv) has 1.25 MiB app slots.
Actual image size, partition compatibility, journal durability, write
endurance and restart handling remain open. The journal allowance does
not promise persistence of in-flight messages or receipts. Re-establish
authority on restart and reject stale generations. No flash layout changed.

## Storage demand under uneven traffic and failures

The [observer](../tools/loracell_memory_probe.py) replays six existing
28-radio scenarios with 16 seeds each. There are 96 four-hour runs,
384 simulated region-hours and 384 hub records. The observation includes
warm-up and drain. The original routing experiment scores applications
during the middle two hours. Every field of every replayed routing result
matched the corresponding [control row](loracell-routes-seeds.csv).
These are the same workloads used for design, with no independent field data.

| Scenario | Largest single outgoing queue | Downlinks after enqueue | Pending DM recovery | Live border IDs | Live proofs if uncapped |
|---|---:|---:|---:|---:|---:|
| Resident first, one guest per host cell | 38 | 811 | 52 | 199 | 668 |
| Resident first, two | 39 | 887 | 52 | 376 | 653 |
| Resident first, four | 37 | 842 | 58 | 694 | 671 |
| Dense, eight with ordinary ordering | 29 | 758 | 48 | 1,294 | 677 |
| Home isolated for 75 minutes | 50 | 802 | 52 | 817 | 657 |
| All hubs directly connected, one link cut | 28 | 854 | 56 | 696 | 672 |

Each column is a maximum across 64 hub observations. Different maxima may
come from different hubs or times. Except for the isolation case, one link
fails for 15 minutes. The two last cases admit four visitors per host cell.

* The largest per-link queue held 50 of 256 objects. All outgoing queues
  at a hub together peaked at 76 at beat boundaries. The sum of their
  individual peaks was at most 122. Keeping full per-link capacity avoids
  extrapolating a smaller shared pool from these particular failure patterns.
* The largest downlink queue observation was 887 of the proposed 2,048
  records. At ten-second boundaries we saw up to 58 of 192 recovery jobs,
  55 optional repeats, 15 feedback jobs and 18 unacknowledged backhaul
  frames across all links. The 32 pending queries per sender in the
  [recovery design](loracell-recovery.md) live on clients.
* The border cache reached 4,096 entries in the dense scenario. It only
  removes expired IDs when full. At most 1,294 accepted IDs had overlapping
  validity. No border cache admission failed. Keep the full table until
  more simultaneous regional flows are tested.
* Every hub filled its 512-entry receipt cache. An observer retaining all
  receipts found up to 677 simultaneously valid proofs. Of 30,196 client
  inquiries arriving at these hubs, 17,023 had a usable proof and **zero**
  would have recovered a currently valid proof evicted from the bounded
  cache. The other inquiries lacked a valid proof at that instant. This
  measures the value of additional storage at query time. It gives no
  confirmation credit for a cache hit. Doubling this pool costs 40 KiB.

### Reading the observations

The [per-hub CSV](loracell-memory-peaks.csv) uses the case, seed and prefix
as the key. The observer samples outgoing backlog, pending custody, downlink
queues, feedback, recovery, optional repeats, proof cache and border cache
at beat boundaries and the end of the run. Samples can miss transient peaks.
It also checks all three downlink queues together after enqueue calls and
reads each link's exact queue high water. The border high water across all
four hubs is repeated in each trial's four rows. Live IDs and proofs count
overlapping intervals from admission or arrival up to, and excluding,
expiry. Probe and proof-hit counts are totals per hub over four hours.

The calculator prices the proposed pools at full allocation. The replay
observes demand without enforcing the newly proposed pool sizes. It
does not measure the Python process as a proxy for microcontroller memory.

### Reproduce and verify

Run from the repository root with Python 3.11 and the standard library.

```sh
python3.11 -B tools/loracell_memory.py size --cells 32 --clients 2048 --networks 64 --links 8
python3.11 -B tools/loracell_memory.py size --networks 512 --padding 16 --ble
python3.11 -B tools/loracell_memory.py csv > /tmp/loracell-memory.csv
cmp /tmp/loracell-memory.csv docs/loracell-memory.csv
python3.11 -B tools/loracell_memory_probe.py --workers 4 > /tmp/loracell-memory-peaks.csv
cmp /tmp/loracell-memory-peaks.csv docs/loracell-memory-peaks.csv
python3.11 -B -m unittest discover -s tools -p 'test_loracell_memory*.py'
```

A future board test should first verify PSRAM detection and placement,
linked IRAM and DRAM, both Wi-Fi roles, and the actual size of every fixed
record. Exercise queue saturation, reconnects, credential refresh and
concurrent PPS and radio work with BLE on and off. Inspect the
[minimum free internal heap and largest free block](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/system/heap_debug.html),
DMA headroom, stack minima and missed deadlines. Verify storage layout
and recovery before claiming any device margin.

Original code and documentation © 2026 Jonathan Yantis, MIT.
Both derived CSV datasets © 2026 Jonathan Yantis, CC BY 4.0.
