# Upgrading a busy legacy backbone

A two-radio tower can keep the existing channel and run native clients on the radio that carries the inter-site traffic. At the highest simulated load, the fourth radio made the largest difference to the number of **handset receipts back within ten seconds**. At half that load, most of the improvement came from moving the inter-site path off the legacy channel.

[Run the simulator](../simulator.md) · [Existing routes](compat-before.csv) · [Mixed towers](compat-handsets.csv) · [Gateway capacity](compat-ingress.csv) · [Implementation](../../tools/loracell_compat_primary.py)

For a smaller installation, use the [ad hoc network guide](../../ADHOCNET.md).
The [two-extension study](../region1/coordination.md) includes local receiver
blocking. The ring comparison below uses a different topology and workload.

## What changes at a site

| Deployment | Fixed legacy radio | Native access | Scheduled backhaul |
|---|---|---|---|
| Existing ring | One per area | None | Four legacy ridge repeaters share the channel |
| Two radios per site | One | Shares the second radio | Ten bidirectional SF9 windows per 10 s across neighbors |
| Three | One | One dedicated | Twelve windows on one dedicated radio |
| Four | One | One dedicated | Two backhaul radios, twelve windows each |

Use one selected MeshCore or Meshtastic profile per run. Existing users keep their devices. The gateway forwards permitted legacy frames across preconfigured paths using six-byte tunnel labels, duplicate suppression, local Wi-Fi and a 30 s expiry. The old inter-site RF route is removed after cutover. There is no Internet path, translation between legacy protocols or automatic access to native users.

**Traffic mix sets demand.** For every 19 cross-area legacy DM and group originals the model adds approximately one native original, rounded per interval. The event case has 49,419 legacy and 2,601 native originals over four seeds per layout. Local DMs, beacons, replies, retries and confirmations also consume airtime. Legacy traffic uses remaining backhaul turns after native work. Legacy clients keep their modeled retries. The tunnel sends each attempt once per hop.

## What people receive

The four-site ring models 24 clients per area. These are deliberate load tests. In the event case each client generates 96 DMs, 16 group posts and three beacons per hour. About half the DMs cross areas. Each number below pools four seeds, two scored hours per seed, with one hour each for warm-up and drain. Every layout uses the same legacy originals. The existing route has eight legacy radios in total. The mixed towers have eight, twelve or sixteen radios. Before migration there are no native clients.

**Cross-area DMs confirmed within 60 seconds** require the actual recipient's response back at the originating handset. The offered load is network-wide.

| Legacy service | DMs/h | Planned | Existing | Two | Three | Four |
|---|---:|---:|---:|---:|---:|---:|
| MeshCore | 2,324 | 18,589 | 18.29% | 97.80% | 97.52% | 97.74% |
| Meshtastic | 2,324 | 18,589 | 31.65% | 85.87% | 85.70% | 85.67% |
| MeshCore | 4,641 | 37,131 | 3.39% | 93.99% | 95.84% | 96.83% |
| Meshtastic | 4,641 | 37,131 | 5.99% | 60.42% | 69.33% | 83.22% |

**Event load** shows how delivery differs from confirmation. The first two columns count a DM once even if the handset retries. Group results count each intended remote listener separately. Each row has 221,184 listener opportunities.

| Legacy service | Radios/site | Far gateway ≤60 s | Handset ≤60 s | Receipt ≤10 s | Receipt ≤60 s | Group reach ≤60 s |
|---|---:|---:|---:|---:|---:|---:|
| MeshCore | 2 | 99.31% | 98.67% | 49.58% | 34,899 | 80.29% |
| MeshCore | 3 | 99.71% | 99.20% | 70.52% | 35,587 | 82.11% |
| MeshCore | 4 | 99.77% | 99.38% | 85.26% | 35,955 | 83.50% |
| Meshtastic | 2 | 96.83% | 95.83% | 20.71% | 22,435 | 61.39% |
| Meshtastic | 3 | 98.84% | 98.23% | 31.60% | 25,742 | 69.84% |
| Meshtastic | 4 | 99.97% | 99.91% | 75.07% | 30,899 | 81.96% |

The Meshtastic event model delivered 37,099 DMs with four radios and returned 30,899 proofs. A lost reverse frame may remain lost because this model suppresses a new receipt for a duplicate at the far handset. The result is sensitive to client firmware, timeout behavior and relay hearing. See the [client model](../loracell-migration.md).

All configurations in the event table confirmed 262/262 native alerts and 784/784 native DMs within 180 s. Each also offered 1,555 unacknowledged native samples. Respectively 1,388, 1,414 and 1,397 arrived for two, three and four radios. These use the same native RF seed across the two legacy protocols. Do not double the sample size. This small native population cannot establish three-nines reliability.

## Isolating the backbone

Injecting 38,400 legacy frames/h into the four-site gateways produced the following deliveries per hour within 30 s. There is no legacy handset path in this experiment. Each layout has four 15-minute scored intervals, a minute of warm-up per seed and 180 s to drain. Native client traffic still competes for turns.

| Frame format | Two | Three | Four |
|---|---:|---:|---:|
| MeshCore | 21,357 | 25,452 | 36,573 |
| Meshtastic | 18,577 | 22,224 | 34,865 |

These figures measure a balanced offered rate across the region. Do not multiply by the number of sites or use them as a handset delivery forecast.

## Radio isolation

The [blanking control](compat-blank.csv) makes a legacy receiver deaf during native transmission at the same site and vice versa. In this severe four-site event case, 60 s receipt rates with two, three and four radios fell to **76.34%, 76.92%, 80.15%** for MeshCore and **54.98%, 57.95%, 61.68%** for Meshtastic. Measure isolation at the actual installation before relying on parallel operation.

## Model boundaries

- The [legacy model](../../tools/loracell_compat.py) includes CAD, half duplex, receiver collisions, hidden transmitters and weaker clients. It uses the repository's MeshCore US SF7/62.5 kHz and Meshtastic MediumFast SF9/250 kHz fixtures. The baseline keeps one ridge relay per legacy link. The migrated arms assume separated local RF areas, eliminating legacy inter-site contention. This is a favorable cutover scenario. Overlapping areas, operating legacy and tunnel routes simultaneously, or changing paths can give very different results.
- The native side is a small access model for this comparison. Each site spends one 160-byte SF9 grant every 10 s, three SF7 uplinks and three downlinks per 5 s when occupied. The native mix is approximately 60% samples, 30% DMs and 10% alerts. Alert work goes first. Native DMs and alarms retry after 20 s until a response arrives or 180 s elapse. Per-hop loss is 3%, with an additional 0.1% local Wi-Fi hypothesis. This experiment does not simulate registration, missed grants, native mobility or the full 24-site scheduler.
- The model reserves the legacy frequency and uses distinct hopping positions for simultaneous transmissions. It assumes enough antenna isolation for co-located radios. The code checks 30 ms guards, rolling native tower TX budgets and calendar conflicts. Coverage, RF isolation, legal operation and gateway interoperability require field validation.

## Reproduce

Use Python 3.11 and fresh output filenames. Omit `--output` for a quick console result. The four commands reproduce the route, handset, ingress and receiver-blocking studies. Compare each output with the corresponding `compat-*.csv` file.

```sh
python3.11 -B tools/simulate.py compatibility --sites 2 4 --seeds 61305 61319 61330 61342 --workers 4 --before --load normal surge packed event --output before.csv
python3.11 -B tools/simulate.py compatibility --sites 2 4 --seeds 61305 61319 61330 61342 --workers 4 --load normal surge packed event --output handsets.csv
python3.11 -B tools/simulate.py compatibility --sites 2 4 --seeds 61305 61319 61330 61342 --workers 4 --ingress 9600 19200 28800 38400 57600 --output ingress.csv
python3.11 -B tools/simulate.py compatibility --sites 4 --seeds 61305 61319 61330 61342 --workers 4 --blank --load packed event --output blank.csv
```

Each CSV includes a trace hash over the intended inputs, including the native plan even when that plan is inactive in the existing-route control. A zero board count denotes this control. Schedule and gateway counters include warm-up and drain. Delivery counts use original creation times in the scored interval.

© 2026 Jonathan Yantis. Documentation and code MIT. Simulation data CC BY 4.0.
