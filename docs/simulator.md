# Run the LoRaCell simulator

[Documentation](README.md) · [Trial data](loracell-refresh/loracell-service-seeds.csv) · [Model limits](loracell-simulator-verification.md)

Use Python 3.11 from the repository root on macOS or Linux. The two
introductory commands need no packages, radios, internet access or credentials.

## 1. Read the published comparison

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

The default pairs two calendars at 28 radios on the municipal ring using
seed `61305`. Each has 416 ordinary clients and 832 extra sensors. The
five-second service window keeps a ten-second authorization frame and
allows early alarm retries. Its [idle-slot queue](beat-stress.md#selecting-a-fixed-5-s-queue)
can repeat group parcels after 5 s and DMs or receipts after 10 s when no
ordinary parcel is selected. ATAK starts off. The JSON reports both arms,
first-listener timing, priority DM receipt and alarm percentiles, and
the fresh directory under `artifacts/local/`. The archived five-second
results predate the idle-slot change.

```sh
python3.11 tools/simulate.py pilot run --graph star --load light --seed 61305
python3.11 tools/simulate.py pilot check --config configs/pilot/shared.json
```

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
