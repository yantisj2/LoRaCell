# LoRaCell 2G (TDMA) · Management airtime

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

Jonathan Yantis · Offline QK-TDMA candidate study · MIT · Generated CSV data CC BY 4.0

[Audit data by site group](loracell-management.csv) · [Passive accounting code](../tools/loracell_management.py) · [Access layouts and delivery outcomes](loracell-active.md)

**First test a smaller LoRa backhaul envelope.** At four dual-radio events, keeping all 52-byte-envelope transmissions and reducing their fixed overhead to 32 bytes would save 531.32 RF seconds per network hour. That is 18.61% of backhaul TX and 7.22% of total tower TX. Shorter identifiers in town grants are the next test for reliability. Neither change requires another radio or another control exchange in the proposed model. Both require a working wire encoding and measurement on the target.

## Where time goes

These are sums of transmitted seconds across 24 sites, averaged over **all four hours** of each of eight seeds per workload. Independent radios can transmit concurrently. The two-layout policy, current messages and real recipient receipts are included. Timing-carrier airtime is kept separate throughout. The 52.97% management share in the dual-radio event case uses tower TX as its denominator. The share including client TX is 45.87%.

| Scenario | Tower TX s/h | Access control s/h | Standalone link status s/h | Management share of tower TX | Backhaul TX s/h | 32 B saving s/h | 24 B ceiling s/h |
|---|---:|---:|---:|---:|---:|---:|---:|
| Field | 4,351.51 | 2,775.69 | 453.04 | 74.20% | 916.37 | 200.61 | 277.30 |
| Sensor-heavy | 4,286.92 | 2,602.80 | 438.78 | 70.95% | 1,018.50 | 208.24 | 288.98 |
| Busy | 5,070.41 | 2,846.24 | 517.24 | 66.34% | 1,168.24 | 241.56 | 334.80 |
| Four events, shared town radios | 6,274.24 | 2,960.08 | 499.34 | 55.14% | 1,773.27 | 312.76 | 432.36 |
| Four events, dual-radio towns | 7,362.96 | 2,960.56 | 939.32 | 52.97% | 2,855.66 | 531.32 | 732.48 |
| LR event overload | 6,890.23 | 3,091.19 | 973.53 | 58.99% | 1,927.76 | 410.89 | 575.02 |
| MR lower peak | 5,062.22 | 2,741.74 | 797.47 | 69.91% | 1,443.69 | 322.42 | 452.75 |
| LR lower peak | 5,430.53 | 3,077.99 | 747.84 | 70.45% | 1,322.12 | 297.13 | 417.89 |

Access control includes full and compact grants, pages, local mini-ACKs, SF10 rescue maps and occasional registration records. Standalone link status is already part of backhaul TX. The management share adds access control to standalone status, without counting headers on data-bearing parcels, user receipts or client gap requests as separate management packets. The modeled QK sequence adds 17.024 s per site-hour if counted separately. No earlier carrier-only airtime limit was applied.

### Four dual-radio events

* Compact grants cost 1,365.71 s/h, full schedules 343.94, rescue maps 1,050.23 and local mini-ACKs 145.36 across the network. The 16 quiet extensions account for 2,059.11 of 2,960.56 access-control seconds. Their unused time cannot automatically relieve the four busy towns.
* Link status comprises 441.16 s/h carrying ready reverse acknowledgements, 496.92 s/h from the repeat budget without a currently ready entry and 1.24 s/h of heartbeat-only traffic. The simulator knows which earlier reports arrived. A real transmitter lacks that information. Preserve four status opportunities. Removing just the heartbeat would barely help.
* Across all transmitters, 91.45% of backbone and feeder turns were used. For town-originated traffic that rose to 94.50%. Data-bearing parcels averaged 40.37% of the available 164 object bytes, including retransmissions. Waiting longer to fill a parcel can worsen chat latency.
* Scheduled return positions were occupied for 4.05% of reserved time including guards across all sites, 17.44% at the four towns and 0.35% at the 16 quiet sites. These openings include priority uses. They also include time a tower must protect because it sent a downlink whose reception is unknown. Reclaim only a position proven unused by the prior transmission ledger, after emergency use. Never infer vacancy from a missing receipt.
* Of 32 town layout changes over 32 network hours, 31 occurred in the warm-up hours and one in the scored hours. Field and sensor runs recorded zero changes including warm-up. The conditional two-layout scheduler removes the need to continually reconfigure quiet sites.

## Ranked experiments

### 1. Carry fewer predictable backhaul header bytes

[The current serializer model](../tools/qk_star.py) budgets a 24-byte protected envelope, 20-byte IPv4 header and 8-byte UDP header on every LoRa hop. Keep Wi-Fi/IP inside the site. At authenticated, stable peer links, try a 32-byte envelope with eight bytes for residual fields or context. Retain the protection, sequence numbers, duplicate handling, ACK window and retry deadlines. Bind the profile to the authorized peer and generation. Require exact reconstruction, reject stale contexts and use the 52-byte format when the link cannot represent the datagram. The 24-byte row assumes every IP/UDP field is derivable. It is an optimistic ceiling.

The audit reprices each transmitted packet at the same spreading factor with the same contents, RF outcomes and opportunities. It claims **no automatic latency gain**. First validate wire compatibility and compare against the same reserved turn endpoints. Then test repacking inside the 216-byte cap. A 32-byte envelope allows seven 24-byte samples or three 48-byte objects plus one sample. The 24-byte floor allows eight samples or four private objects. Never wait for a new object to fill a parcel. Separately test whether an earlier authenticated receive completion can meet an existing onward cutoff with measured processing and local Wi-Fi time. Retain the half-duplex calendar.

### 2. Keep more repair history in existing town grants

For the event case, **24,257 of 38,400 compact town grants** omitted one or more of the four prior selector lists. Each SR town admits 24 users in a 128-seat plan. Test a stable five-bit local identifier with authenticated admission binding for at most 32 clients, keeping the physical seat assignment independent. The current maximum 41 selector bytes hold 46 seven-bit names or 65 five-bit names.

Repricing the actual winner and history lists against **each grant's original byte count** leaves 12,378 shortened grants (32.23%) if the binding is already available, or 16,188 (42.16%) if two additional bytes are required and the old format remains available. Unambiguous format selection and binding are assumptions. The price test does not prove either encoding is safe or that missed messages recover. Simulate missed grants, stale aliases, rapid reuse, roaming, the 33rd admission and fallback. Current grant authority must stand alone. The four access repair lists, four backhaul status opportunities and endpoint delivery receipts have different roles.

### 3. Spread optional copies only where collisions persist

The LR overload produced 759.28 first-window attempts per network hour, including 350.84 colliding attempts. The second window had 74.94 attempts with 1.44 colliding. Test a deterministic split by authorized client and beat for early arrivals when both windows fit. Keep late arrivals, alarm service, ordinary access, fresh grants and the one-hour layout cooldown intact. Do not enable this across all profiles. The delay to a later window can lose the next downlink. Compare with a fixed layout using matched arrivals, independent random streams, queue overflow, weak replies, ten-second delivery and receipts. The counters include the whole 24-site LR stress network.

### Protections and target margins

Keep full schedules every 60 s, current authenticated grants, all alarm opportunities and endpoint receipts. A conditional signed SF10 recovery map alone costs 106.35 s/h per supporting site, but a [different fallback experiment](loracell-fallback.md) showed increased losses when opportunities were reduced. Cost alone does not make a control expendable.

A ring hub has five spoke peers and two backbone neighbors. A possible incremental allocation is 14 directed templates of 32 bytes plus two serialized 216-byte buffers, **880 bytes** before alignment, keys, queue state and task stacks. A dense 32-entry local mapping can use fixed arrays. Seven full 256-record outbound queues would consume 86,016 bytes for 48-byte records alone. Use a bounded shared object pool with per-peer references and protected admission for priority traffic. Stress pool exhaustion before changing queue limits.

[Espressif lists 512 KB of on-chip SRAM shared between code and data](https://documentation.espressif.com/esp32-s3_datasheet_en.pdf). Available internal heap on the intended image is unknown. Avoid per-packet allocation, general-purpose compression and searches through peer queues in the radio deadline path. Measure [minimum free internal heap and largest available block](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/system/heap_debug.html), stack low-water marks, maximum encode/decode and authentication time, missed cutoffs and simultaneous Wi-Fi/radio pressure. No target was built or operated. These estimates establish neither memory margin nor timing qualification.

## Reproduce

Run the [active study](loracell-active.md) with its cache, then run the passive audit. Omitting the cache check allows the audit to run on its own. It reconciles actual control, client, downlink and relay TX against the simulator. With the cache check it also compares each run's published outcome fields with the original trial. Columns ending in `minus8`, `minus20` or `minus28` before the units are reductions on the same transmissions. They overlap and must not be added across alternative sizes.

```sh
python3 -B tools/loracell_management.py --workers 8 --check-cache artifacts/local/active-study > docs/loracell-management.csv
python3 -B -m unittest discover -s tools -p 'test_qk_active.py'
```
