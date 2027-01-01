# When a short reading saves airtime

Keep the original in the sensor tower's existing custody window until its collector acknowledges the parcel. Start with labels on the collector hop for frequently repeated values. The optional client extension helps the busiest repetitive streams, but it also costs grant space and listening time. Leave changing power registers and raw multi-field measurements in full. All alarms travel in full.

[Source](../../tools/loracell_sensor_cache.py) · [108 workload runs](sensor-cache.csv) · [18 fault runs](sensor-faults.csv) · [Input sequences](sensor-traces.csv) · [Tests](../../tools/test_loracell_sensor_cache.py)

## What the receiver records

A new sample must arrive in an authenticated frame. Reusing a value has no effect on the time of measurement. A four-byte reference carries a type bit, seven bits of tower-local seat number, eight bits of age back to the full value, and the low 16 bits of the new sample's 10 s epoch. The collector expands the epoch against the current frame, checks the exact base epoch and emits the new timestamp with that value. A packet arriving at 12:04 can report the same 21.3 °C measured again at 12:03, using the value from 12:00. Retrying that packet at 12:05 still describes 12:03. Silence creates no samples.

- Each seat belongs to one sensor, schema, authorization context and route. A context change must clear the binding and start with a full sample. The simulation assumes authenticated frames and stable seat assignments. It tests low-counter wrap, stale bases and changed values. Arbitrary timestamps, additional fields or changes to quality, units or authorization require full records. There is no lossy rounding in the cache.
- One base can serve three subsequent 180 s reports. Force full after 54 ten-second epochs. Never relabel a retry, an alert or a parcel carrying other services. A rejected reference blocks acceptance of the entire sensor parcel. A later full copy uses the same custody sequence. A receiver that already accepted it suppresses duplicate delivery and can acknowledge it again.
- The last hop waits for a positive custody ACK of a full base. On missing ACK, resend the original at the next normal retry. Two unconfirmed labeled parcels on the same directed link within 180 s without a clean labeled confirmation suspend labels there for 30 minutes. This includes lost ACKs, so ordinary RF loss can switch off an otherwise valid cache. Full frames stay eligible.
- First-hop labels need a separate agreement. The tower can name acknowledged seats in the next compact grant if space remains. Charge one header byte plus one per seat. This study drops 10% of these acknowledgements independently. No base confirmation means the sensor continues sending full readings. The client receives no end-to-end sensor receipt.
- The pool holds one value per eligible seat and separate access and collector base epochs. Fixed seat assignment prevents churn. Other seats use full readings. A 64-entry table needs 1 KiB just for 16-byte values, plus seat, time and validity fields. The collector keeps separate state per feeder. The model retains full originals in the eight-parcel window regardless of cache content. Neither flash persistence nor RAM use on a device has been measured.

## How much airtime was saved?

Percent savings are relative to no cache. The denominator is **all transmitted access and feeder packets containing routine readings**, including unrelated packed bytes and retries. Additional grant time is subtracted from savings. Negative means more airtime. No saved interval is resold. Net network savings use all modeled native client and tower transmissions over the full run, including warm-up and drain.

| Workload | Unchanged | Last only | First only | 32 + 32 split | 64 pooled | 64 pooled, wait for repeat | Whole network with wait |
|---|---:|---:|---:|---:|---:|---:|---:|
| Occupancy | 98.88% | 2.31% | 2.63% | 3.32% | 4.92% | 4.92% | 0.52% |
| Temperature | 74.42% | 1.87% | 1.47% | 2.16% | 3.33% | 3.07% | 0.37% |
| Temperature and humidity | 65.76% | 1.67% | 1.02% | 1.87% | 2.70% | 2.56% | 0.32% |
| Temperature, humidity and CO₂ | 1.03% | 0.10% | −2.47% | −1.54% | −2.37% | 0.07% | 0.01% |
| Laundry submeter | 76.59% | 2.19% | 2.85% | 3.70% | 5.04% | 5.14% | 0.73% |
| Real power and voltage | 0.18% | 0.00% | −1.42% | −0.91% | −1.42% | ≈0% | ≈0% |
| Cumulative energy | 0% | 0% | −2.81% | −1.73% | −2.81% | 0% | 0% |
| Mixed district | 46.84% | 1.63% | 0.57% | 1.60% | 2.20% | 2.96% | 0.22% |
| Synchronized incident | 67.23% | 2.08% | 1.71% | 2.53% | 3.80% | 4.05% | 0.37% |

Waiting for the first repeat before sending a grant confirmation nearly eliminates the cost of unhelpful confirmations on changing streams. It still requires clients to check grants. The mixed district logged 66,512 possible grant checks across four scored network-hours. The RF cost of grant extensions is included. Listening energy is not measured.

The 24-site municipal ring uses 28 radios, 1,248 clients, five-second service and concurrent DMs, groups and priority traffic. Each policy uses seeds 61305 and 61319 with two scored hours per seed. The waiting policy returned 23,168/23,168 labeled parcel confirmations including 4,513 full fallbacks and nine rejected labels. It delivered 6,912/6,912 alarms. This says nothing about readings lost before a label could be sent. The mixed district received 124,946/145,920 routine samples compared with 125,119 without labels. In the one-minute laundry workload only 234,408/299,520 arrived under either plan. The four-sample client buffer and appointment cadence matter more than label width in that workload.

## Collector faults

| Occupancy with waiting policy | Labeled parcels ACKed / sent | Full fallbacks | Cache misses | Suspensions | Savings on affected packets |
|---|---:|---:|---:|---:|---:|
| Ordinary | 3,944 / 3,944 | 791 | 2 | 119 | 4.92% |
| One cold cache | 3,684 / 3,684 | 756 | 26 | 121 | 4.72% |
| Repeated cache loss | 2,381 / 2,381 | 625 | 163 | 139 | 3.62% |
| Additional 20% feeder erasure | 1,677 / 1,677 | 609 | 0 | 144 | 3.34% |

Each fault uses its own plain control. Cold loss clears only the collector's value cache after the first scored hour. Repeated loss clears it at most once per 40 seconds thereafter on each active feeder. The transport sequence window and source custody survive. Losing the tower's pending originals, rebooting both endpoints, handoff while a label is in flight and cryptographic wire encoding are outside this test.

## Inputs and reproduction

The [trace builder](../../tools/loracell_sensor_traces.py) converts two UCI datasets into masks of consecutive equal readings. Each simulated device starts at a seeded offset. A changed field creates a new value version. Missing power readings always break equality. These are workloads synthesized from one office and one home. Their prevalence and correlation across a city remain unknown.

- Luis Candanedo, [Occupancy Detection](https://doi.org/10.24432/C5X01N), UCI, 2016. Every third training record. Occupancy, temperature at 0.1 °C, temperature plus humidity at 0.5 percentage points, or three unrounded channels. These are device reporting formats chosen before the cache comparison.
- Georges Hebrail and Alice Berard, [Individual Household Electric Power Consumption](https://doi.org/10.24432/C58K54), UCI, 2006. First 43,200 minutes of submeter 2 and active power plus voltage. A 15-minute total register changes on any positive consumption. Both datasets and the derived masks use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- The district assigns one of seven profiles uniformly per client. The incident starts 45 minutes into scoring with 15 minutes of synchronized changing readings. Minute reports batch three per ordinary 180 s opportunity. The model retains actual RF erasures, queue limits and expiry. Repacking a failed parcel can change downstream scheduling, so compare matched offers and keep all resulting misses.

```sh
python3.11 -B tools/loracell_sensor_cache.py normal.csv --workers 4 --seeds 61305 61319 --arms plain last auto pool first split
python3.11 -B tools/loracell_sensor_cache.py faults.csv --workers 4 --seeds 61305 61319 --scenes occupancy --arms plain last auto --faults cold flap loss
```

To rebuild the input masks, save [the office archive](https://archive.ics.uci.edu/static/public/357/occupancy+detection.zip) as `office.zip` and [the power archive](https://archive.ics.uci.edu/static/public/235/individual+household+electric+power+consumption.zip) as `power.zip` in the same directory. Run `python3.11 -B tools/loracell_sensor_traces.py DIRECTORY masks.csv`. The builder verifies both source digests.

© 2026 Jonathan Yantis. Code and documentation MIT. Original simulation outputs CC BY 4.0.
