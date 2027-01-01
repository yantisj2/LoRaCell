# Coordinating gateway radios across two extensions

[Gateway migration](gateways.md) · [Simulator](../../tools/loracell_coord.py) · [Tests](../../tools/test_loracell_coord.py)

**LoRaCell 2G (TDMA) uses a coordinated calendar and one-beat feedback for this two-extension simulation.** Gateways protect receive windows, wait one five-second beat for feedback and allow up to three attempts per sensor hop. Scheduling alone left about 15% of readings missing. The third opportunity improved consistency. Legacy receipts still fell slightly against an equally coordinated site sending each report once.

The route is a sensor at C, its serving radio, gateway A, gateway B, the serving radio at D and the subscriber. The reverse path starts at D. Each report has five radio legs. Two single-radio extensions serve the native users. Each gateway has one fixed legacy radio, an access and feeder radio, and one trunk. The link between gateways is LoRa. Wi-Fi stays within each site.

## Validation at the busiest load

Twenty-four additional seeds offered **110,640 cross-site legacy DMs and 27,762 sensor reports per protocol** across 48 measured hours. That averages 2,305 legacy DMs and 578 sensor reports per hour, alongside local DMs, group posts, native DMs and alerts. The table compares the same offered originals under the same coordinated calendar. A direction passes only above 99% in that individual seed.

| Legacy service | Attempts per sensor hop | Received within 180s | Direction tests above 99% | Legacy DM receipts within 60s |
|---|---:|---:|---:|---:|
| MeshCore | 1 | 85.477% | 0/48 | 90.248% |
| MeshCore | Up to 2 | 99.575% | 46/48 | 90.220% |
| MeshCore | Up to 3 | 99.975% | 48/48 | 90.198% |
| Meshtastic | 1 | 85.070% | 0/48 | 70.626% |
| Meshtastic | Up to 2 | 99.568% | 43/48 | 70.289% |
| Meshtastic | Up to 3 | 99.982% | 48/48 | 70.258% |

With three attempts, MeshCore coexistence delivered 13,792/13,798 readings from C and 13,963/13,964 from D. Meshtastic coexistence delivered 13,794/13,798 and 13,963/13,964. The worst individual direction achieved 99.65%. Each protocol returned all 14,082 native DM receipts within 180 seconds and delivered all modeled alerts. No queue overflow, sensor cache eviction or feedback queue loss occurred in these three-radio validation runs.

**The receipt cost is measurable in these runs.** MeshCore returned 55 fewer legacy receipts and Meshtastic 408 fewer. Both matched or improved on the one-copy result in only 10 of 24 seeds. The worst losses in a seed were 1.10 and 2.66 percentage points respectively. No zero-cost or field reliability guarantee follows from these trials.

- **Latency** fell behind for sensors. The share delivered within ten seconds changed from 75.91% to 66.76% alongside MeshCore and from 75.16% to 66.75% alongside Meshtastic. Native DM delivery within ten seconds remained above 83% in both cases.
- **Airtime** increased by an average 12.11 and 11.74 LoRaCell transmit seconds per gateway-hour respectively. Across all radios and native clients, incremental native data and feedback airtime was about 210 seconds per hour. The per-gateway numbers exclude its fixed legacy radio. The network figure excludes fixed grants and counts only the additional portion of a shared parcel.
- **Groups** reached 69.93% of legacy recipients alongside MeshCore and 65.43% alongside Meshtastic within 60 seconds. The one-copy results were 69.93% and 65.70%.
- **Longer feedback wait** gave 99.989% and 99.986% sensor delivery with a three-beat timer. It saved roughly three gateway transmit seconds per hour versus the one-beat timer. Legacy receipts were 90.26% and 70.26%. Retain the shorter timer for quicker recovery.

## What the radio schedule can fix

In the first eight heavy-load seeds, the stricter uncoordinated model returned just 58.84% of MeshCore and 41.69% of Meshtastic legacy receipts. With three attempts and coordination, they reached 89.98% and 69.69%. The isolated reference reached 97.48% and 84.28%. These figures use the same eight seeds. They are separate from the validation table.

1. The retimed feeder is now the default in `region1-upgrade`. Put the inbound feeder early and the outbound feeder near the end of the five-second beat. Coordination shifts the opposite side by 410 ms where a dedicated trunk permits it, aligning transmit and receive directions across radios.
2. Publish each gateway's receive turns locally. Hold fixed-channel gateway transmissions until they can finish outside those intervals. Keep carrier sensing, expiry, client retries and recipient-generated receipts. No remote handset knows the LoRaCell calendar.
3. When a fixed-channel reception is in progress, check every 25 ms. Allow up to 150 ms delay on trunk transmissions, 225 ms toward a branch and 125 ms on a gateway grant. The receiver listens on the original hopping center. Shrink a late frame to fit its original turn with 30 ms guard. A 150 ms wait reduces the maximum from 216 to 147 bytes. Native records and best-effort legacy labels share a physical frame and its loss.
4. Repeat sensor records in separate opportunities. Suppress duplicates after successful reception and the modeled local transfer. A gateway cancels its next copy only after receiving a link-local report identifier. Reserve one count byte and three bytes per identifier. Gateways use spare reverse payload space. A branch can also return a short feedback-only frame. Other legs repeat without feedback. The application gets no sensor receipt. Legacy tunnel frames never gain retries.
5. Cap the recent record cache and reverse feedback queue at 192 entries each. The largest observed recent cache held 51 entries. This study does not measure device memory.

The coordinated arms recorded zero LoRaCell frames lost to a simultaneous local transmission. The legacy receivers still missed packets when unscheduled handsets started during LoRaCell transmission. The stricter model checks the entire receive interval for tunneled legacy frames as well as native frames. The earlier blanking sensitivity in the migration report did not include all of those overlaps.

## Limits and smaller installations

- At two radios per gateway, the heavy Meshtastic case still overflowed the legacy queue 1,074 times across four runs with three sensor attempts. A fourth radio did not consistently improve legacy receipts. More radios cannot supply antenna isolation.
- At the lighter native mix of one original per 19 legacy remote DMs and group posts, aggregate sensor delivery with three attempts was 100% and 99.94%. One Meshtastic direction missed a single report in 97 and fell to 98.97%. Small denominators matter.
- The model assumes 3% independent losses per LoRaCell frame, a shared outcome for every record in that frame and 0.1% loss per local transfer. Five independent radio legs alone yield about 85.9% one-shot success. Sustained fades, interference during CAD, actual radio switching, driver latency and antenna placement require field measurements. The two gateway radios have no local native client demand in this layout. Shifting their grant windows does not certify schedules with local clients.
- Both `coordinate` and the two-branch rows in `region1-upgrade` default to `link3`. This change is confined to the simulator.

## Replay

[Validation trials](data/validation.csv) · [Pooled counts](data/validation-summary.csv) · [Calendar controls](data/event-summary.csv) · [Radio counts](data/hardware-summary.csv) · [Lower load](data/packed-summary.csv) · [Longer feedback](data/patient-summary.csv)

Use Python 3.11. The first command runs the eight-seed comparison with both native mixes. The next compares schedules on 24 further seeds. All trials use the existing four-hour migration workload with the middle two hours scored. Matched workloads share input hashes. Different schedules consume different random draws as packets and retries change.

```sh
mkdir -p artifacts/local
d=$(mktemp -d artifacts/local/coord.XXXXXXXX)
python3.11 -B tools/simulate.py coordinate "$d/event.csv" --summary "$d/event-summary.csv" \
  --policies isolated strict align control protect link link3 \
  --seeds 61305 61319 61330 61342 61368 61383 61392 61407
python3.11 -B tools/simulate.py coordinate "$d/validation.csv" --summary "$d/validation-summary.csv" \
  --copies 6 --seeds $(seq 61500 61523) --policies control link link3
python3.11 -B tools/simulate.py coordinate "$d/patient.csv" --summary "$d/patient-summary.csv" \
  --copies 6 --seeds $(seq 61500 61523) --policies control link3 patient
python3.11 -B tools/simulate.py coordinate "$d/hardware.csv" --summary "$d/hardware-summary.csv" \
  --boards 2 4 --copies 6 --policies control link link3
python3.11 -B tools/simulate.py coordinate "$d/packed.csv" --summary "$d/packed-summary.csv" \
  --load packed --copies 6 --policies control link link3 \
  --seeds 61305 61319 61330 61342 61368 61383 61392 61407
```

`--copies` sets the number of offered native streams per 19 legacy originals. The policy sets sensor redundancy. `isolated` disables co-site blanking. `strict` models it without coordination. `align` protects scheduled receives. `control` adds bounded deferral and packing. `protect` and `three` repeat blindly. `link` and `link3` add gateway feedback. `patient` extends the feedback timer. The raw file preserves counts in both directions. Summary percentages pool original demands. Paired deltas use the one-copy control for each seed.

Simulation data © 2027 Jonathan Yantis, CC BY 4.0. Code and documentation MIT.
