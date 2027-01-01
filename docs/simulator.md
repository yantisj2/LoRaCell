# Run the LoRaCell 2G (TDMA) simulator

[Documentation](README.md) · [Trial data](loracell-refresh/loracell-service-seeds.csv) · [Model limits](loracell-simulator-verification.md)

Use Python 3.11 from the repository root on macOS or Linux. The two
introductory commands need no packages, radios, internet access or credentials.
The default runs five-second service. Use `--saved` to inspect earlier trials.
For an HTV4 and T096 link, [rehearse a field trial](loracell-core/lab-recipes.md#rehearse-offline)
separately with the firmware schedulers.

## Test a local deployment

[Customize a Region 1 layout](loracell-core/auto-mesh.md) to check tower
admission and receipt return. The placement run scores joins. The growth run adds
an hour of mixed traffic from the first site startup.

```sh
python3.11 -B tools/simulate.py auto-mesh configs/auto-mesh/town.json
python3.11 -B tools/simulate.py auto-mesh configs/auto-mesh/town.json --growth
```

[Operator figures](../DATASHEET.md) · [Repeat the capacity sweep](capacity/method.md#engineering-runs) · [Municipal service tiers](capacity/qos-peering.md) · [Gateway migration](capacity/compatibility.md)

To test municipal backup routing on a 24-site ring, use a fresh file for each run.
Only approved alerts, urgent messages and their application receipts take the
alternate route with `--backup`. Add `--share-spare` to allow ordinary
traffic on spare turns. Without either flag the alternate is off.

Use the [municipal fallback study](capacity/municipal-rescue.md) to replay a
silent sensor, a neighboring receiver and a full border queue. The study runs
separately and leaves the service defaults unchanged.

```sh
python3.11 -B tools/simulate.py municipal primary.csv --mix balanced --seeds 61305
python3.11 -B tools/simulate.py municipal protected.csv --backup --mix balanced --seeds 61305
```

The [Bluetooth hotspot study](loracell-core/hotspot.md) runs two client radios
through a single tower. Compare individual and batched messages with
`python3.11 -B tools/simulate.py hotspot --help`. The study also reads
hotspot policy from a validated digital twin.

For private installations, start with the [ad hoc datasheet](../ADHOCNET.md)
and [Region 1 replay commands](region1/region1.md#reproduce).
The [gateway upgrade study](region1/gateways.md) compares matching MeshCore and
Meshtastic pairs, shared trunks, a busy hub and new LoRaCell branches.
[Coordinate gateway radios](region1/coordination.md) to test receiver blanking,
sensor delivery in both directions and the effect on legacy receipts.
Both `coordinate` and the two-extension case of `region1-upgrade` use
`link3` by default. Each gateway waits one five-second beat for feedback.
Use `--policies control link link3` with `coordinate` to compare the alternatives.

## 1. Read the archived comparison

```sh
python3.11 tools/simulate.py --saved
```

This reads the saved 24-site trials. Each configuration uses the same
416 clients, four traffic seeds and three hub layouts. Demand moves
between towns. The 12 runs per configuration cover 202,536 planned DMs
in 24 scored hours, or **8,439 DMs/hour** across the whole network.

| Output | Meaning |
| --- | --- |
| Delivered | The recipient decoded the DM before the conversation closed. |
| Proof ≤60s | The sender received the recipient’s receipt within 60 seconds of that DM becoming ready. |
| Confirmed | The receipt reached the sender before the conversation closed. |
| ≥99% runs | Runs in which at least 99% of all planned DMs were confirmed. |

Each conversation has six planned DMs and closes one hour after its
opening DM. Later replies have less time. If the second DM is lost and
blocks four replies, all five count as misses. A tower ACK does not
confirm a DM. A receipt does not establish that a person read it.

Rates pool message counts. For example, 28 radios returned 200,876
receipts for 202,536 planned DMs (99.18%). Only 9 of 12 runs cleared
99%. [Inspect the outliers and retry order](loracell-refresh/findings.md).

## 2. Run a new experiment

```sh
python3.11 tools/simulate.py
```

The default runs five-second service on the 28-radio municipal ring using
seed `61305`. It has 416 ordinary clients and 832 extra sensors. The
five-second service window keeps a ten-second authorization frame and
allows early alarm retries. Its [idle-slot queue](beat-stress.md#selecting-a-fixed-5-s-queue)
can repeat group parcels after 5 s and DMs or receipts after 10 s when no
ordinary parcel is selected. ATAK starts off. The JSON reports 23,040 outer uplink slots over two scored hours,
first-listener timing, priority DM receipt and alarm percentiles, and
the fresh directory under `artifacts/local/`. The archived five-second
results predate the idle-slot change.

```sh
python3.11 tools/simulate.py pilot run --graph star --load light --seed 61305
python3.11 tools/simulate.py pilot check --config configs/pilot/shared.json
```

Use `pilot run --archive-control` only to replay the earlier 10 s
service schedule alongside the current profile. It has 11,520 outer uplink
slots over the same two hours. See the [archive](archive/ten-second/index.md)
and [datasheet checks](capacity/method.md) for configuration and evidence.

See the [pilot guide](five-second/README.md) for native dependencies, ATAK
profiles, discovery, limits and replay. Use `pilot run` for the new service
when specifying options. Comparison flags outside `pilot` retain the
original experiments.

### Repeat the original comparison

```sh
python3.11 tools/simulate.py --plans range range4
```

This builds a star, uses seed `61305` at light load
(`eighth`) and compares one radio per site with a second radio at each
of four hubs. Each layout gets 1,230 planned DMs over two scored hours.
The model simulates four hours including warm-up and time for receipts
to return. It uses a fresh temporary directory and prints progress to
standard error.

Change one input at a time. Try the same busy ring with and without
extra hub radios, then read the corresponding saved trials.

```sh
python3.11 tools/simulate.py --graph ring --load plus --seed 61305 --plans range range4
python3.11 tools/simulate.py --graph ring --load plus --seed 61305 --plans range range4 --saved
```

The two runs use the same planned traffic. The original scheduler can resolve
equal retry times in different orders, so outcomes can vary. The
[ordered replay](../tools/loracell_repair_order.py) measures that effect.

| Option | Choices |
| --- | --- |
| `--graph` | `star`, `line`, `ring`, or `all` for the links between hubs |
| `--load` | Try `eighth` for light traffic, `event` for a busy event, `plus` for the paper comparison or `quad` for overload. Use `--help` for all levels. |
| `--steady` | Keep the same four towns busy instead of shifting demand. |
| `--seed` | Select one traffic seed. Saved runs use 61305, 61319, 61330 and 61342. |
| `--plans` | Choose one or more entries below, separated by spaces. |

| Plan | Infrastructure |
| --- | --- |
| `range` | 24 LoRaCell radios, one per site |
| `range4` | 28 radios, four hubs each gain a second radio |
| `faster` | 36 radios, extra backhaul with one client radio per town |
| `expanded` | 48 radios, additional town downlinks and feeder capacity |
| `us` | MeshCore US |
| `mediumfast`, `longfast` | Meshtastic MediumFast and LongFast |

The mesh comparisons use 24 radios on one channel and allow direct
client paths. LoRaCell messages pass through towers. Presets, receiver
overlap, retries and traffic assumptions affect results. These are
simplified models of other protocols. The offered load describes
how much traffic the test generates. Field capacity remains unverified.

## 3. Inspect individual trials

Use the [study driver](../tools/loracell_service.py) for CSV output.
The following command creates a fresh directory on each invocation.
It writes one row per plan to `summary.csv` and one per seed and plan
to `runs.csv`.

```sh
mkdir -p artifacts/local
run=$(mktemp -d artifacts/local/experiment.XXXXXXXX)
python3.11 -B tools/loracell_service.py \
  --graphs star --levels eighth --plans range us \
  --seeds 61305 61319 --workers 2 --cache "$run/cache" \
  --per-seed "$run/runs.csv" > "$run/summary.csv"
echo "$run"
```

Check `trace` and `all_planned` before comparing the same seed across
plans. Divide `all_delivered`, `proof60` and `all_verified` by
`all_planned`. Use `landed / samples` for routine sensors,
`alarm_done / alarm_n` for critical reports and
`listeners60 / regional_wanted` for regional group reach within a
minute. Each regional post has 103 intended listeners. Group messages
and routine sensors do not generate DM receipts.

The [scoring code](../tools/loracell_delivery.py) defines the counters.
The [full rebuild](loracell-refresh/findings.md#rebuild) runs 3,024
simulations, including separate venue and regional studies. Start with
the small run above.

## 4. Exercise the compiled controller

With Make and a C11 compiler available as `cc`, run `make smoke`.
It builds the [R2 controller](loracell-r2.md) in a temporary directory
and prints four CSV rows for a [backbone outage](loracell-outage.md).
Compare `weak_confirmed / weak_n` within the same household size.

This experiment uses C for queue and local Wi-Fi decisions. The 416-client
comparison uses the Python scheduler. Keep the two populations separate.
For the complete test suite and offline website, see
[contributing](../CONTRIBUTING.md).

## 5. Regional group delivery

Use the [regional group study](loracell-groups/findings.md) to compare native multicast with spare downlinks or local unicast. The example runs the same 28 radios, ring and light traffic as the corresponding service example. Group size includes the author.

~~~sh
mkdir -p artifacts/local
trial=$(mktemp -d artifacts/local/groups.XXXXXXXX)
python3.11 -B tools/simulate.py groups "$trial/runs.csv" --summary "$trial/summary.csv" \
  --members 24 104 --policies base early spare --workers 4
python3.11 -B tools/simulate.py groups "$trial/pairs.csv" --members 24 --placement pairs \
  --policies base spare ack2 --loads event
~~~

The first command compares 23 and 103 listeners. The second puts two members at each of 12 sites. Check both the share of listener opportunities delivered and the share of posts that reached everyone. The published seven-plan comparison continues to use its original service settings.

### Coordinate feeder and backbone turns

The [two-pass study](loracell-waves/findings.md) keeps 28 radios and the same client appointments. Compare the current calendar with two coordinated passes per beat. The optional path ledger counts only routes that cross both feeders and at least one backbone link.

~~~sh
mkdir -p artifacts/local
trial=$(mktemp -d artifacts/local/waves.XXXXXXXX)
python3.11 -B tools/simulate.py waves "$trial/runs.csv" --summary "$trial/summary.csv" \
  --paths "$trial/paths.csv" --members 24 104 --modes current dual late --workers 4
~~~

`Same beat` closes at the first boundary after publication. `By 10s` allows ten seconds from publication. Both count individual listeners. `All 60s` counts posts received by everyone within a minute. Use `--policies base` to leave out the optional broadcasts.

### Test earlier access and feeder reliability

Use [the two-pass calendar](loracell-waves/findings.md) as the control for the [sender access and forwarding experiments](loracell-express/findings.md). The command adds `dual` automatically. It compares a second copy on SF7 with the same strategy using SF9 on outer uplinks. Both variants below assume the two transmissions can share a loss.

~~~sh
mkdir -p artifacts/local
trial=$(mktemp -d artifacts/local/express.XXXXXXXX)
python3.11 -B tools/simulate.py express "$trial/runs.csv" --summary "$trial/summary.csv" \
  --modes shared sf9-shared --loads eighth half --members 24 104 --workers 4
~~~

Check `reach10` for the percentage of listeners served within ten seconds and `passed50` for how many individual runs exceeded 50%. Check `proof`, `critical`, `fresh` and `tower_s_h` for receipt, sensor and airtime costs. One seed on one ring is a quick check. The linked study includes all three topologies.

### Select SF9 from observed feeder losses

Use the [adaptive feeder study](loracell-adapt/findings.md) to compare a whole-link switch with protection for selected packets. Both retain the earlier sender opportunity, the two-pass backbone and the bounded SF7 copy rule. The simulator always adds the original two passes, improved SF7 and blanket SF9 as matched controls.

~~~sh
mkdir -p artifacts/local
trial=$(mktemp -d artifacts/local/feeders.XXXXXXXX)
python3.11 -B tools/simulate.py feeders "$trial/runs.csv" --summary "$trial/summary.csv" \
  --modes link24 link30 data24 repair24 --loads eighth half --members 24 104 --workers 4
~~~

Compare `reach10` and `passed50` with `proof`, `critical` and `fresh`. The first hour collects evidence. Use `scored_s_h` for tower transmit seconds per hour after learning and `steady_saved_pct` for the fraction of blanket SF9's **additional** cost recovered in those hours. The `full_` columns include startup and drain.

### Book feeder formats before transmission

Use the [scheduled feeder comparison](loracell-booked/findings.md) to test selective SF9 without preamble-based format selection. Each receiver selects the spreading factor before each appointment. `wide` separates SF7 status and payload time, `book` uses a fixed split, and `paced` keeps the previous slots but waits to repeat empty ACKs. The hourly link decision and both group sizes are included.

~~~sh
mkdir -p artifacts/local
trial=$(mktemp -d artifacts/local/booked.XXXXXXXX)
python3.11 -B tools/simulate.py booked "$trial/runs.csv" --summary "$trial/summary.csv" \
  --graphs star line ring --members 24 104 --loads half --modes wide book paced --workers 4
~~~

The command reuses matching `dual`, `shared`, `sf9-shared` and `data24` trials from the preceding study. Use `--refresh` to rerun the controls. Compare `deaf_h` for transmissions missed during schedule disagreement, `steady_saved_pct` for extra transmit time recovered and `passed50` for consistency. Use `wide-loss` to suppress schedule updates for the first minute of each hour.

## 6. Dedicated legacy backhaul

Use [dedicated legacy backhaul](loracell-discovery/capacity.md) when each site serves an existing legacy channel and all LoRaCell airtime is available for inter-site transport. Select one legacy profile per trial. The simulator assumes an approved route between separate RF segments.

~~~sh
python3.11 -B tools/simulate.py legacy-backhaul --protocol meshcore --sites 3 --ingress 19200
python3.11 -B tools/simulate.py legacy-backhaul --protocol meshtastic --sites 3 --load event
~~~

The first command measures gateway throughput. The second includes handsets, group traffic and return receipts. The two default plans compare one backhaul radio per site with a second at the hub. Use `--sites 2` for a direct pair or `--sites 4` for a ring.

## 7. Dormant sensors and controller memory

[Replay the 4/6 sensor calendar](loracell-dormant.md) with 20,000 to 32,767 network IDs. Compare staggered reporting and simultaneous batches, inspect queue peaks and test the HTV4 R2 memory reserves with the compiled controller.

[Role allocation and memory profiles](loracell-pools.md) · [LoRaWAN comparison](lorawan-study.md) · [HTV4 offline diagnostics](htv4-diagnostic.md)

## 8. Discover nearby sites

The [public beacon study](loracell-site-beacons.md) compares shared windows, separate site visits and alternating centers. It counts first contact with any network, contact with a specific site, and how long towers take to hear unpeered neighbors. Discovery is separate from [authorized tower commissioning](loracell-discovery/findings.md).

~~~sh
python3.11 -B tools/test_loracell_site_beacons.py
python3.11 -B tools/loracell_site_beacons.py --runs 1024
~~~

For hardware observations, see the [two-board bench](two-node-test.md). The bench tests scheduled packets and receipts. It does not transmit discovery beacons.
