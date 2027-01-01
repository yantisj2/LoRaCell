# LoRaCell 2G (TDMA) · Region 1 private networks

[Ad hoc datasheet](../../ADHOCNET.md) · [Simulator guide](../simulator.md) · [MeshCore and Meshtastic upgrades](gateways.md) · [Formation model](../../tools/loracell_region1.py) · [Service model](../../tools/loracell_region1_air.py)

**Start with one fixed founder and use Extend for the rest.** A conventional town worked reliably through eight single-radio sites. Beyond eight, check the interference map, route length and traffic concentration before promising service. A long road admitted every tower and still lost nearly one in six DM receipts.

These are offline five-second simulations. Site counts are totals across all networks. The 128-seed placement tests and the 16-seed traffic tests answer different questions.

## Starting a network

- **Auto** scans for five minutes. The model assumes the installer permits a blank first unit to create a network. Its independent authority selects a free, locally visible nine-bit network number in private region 1. A provisioned unit recovers its existing identity. An observed refusal leaves the unit waiting.
- **Extend** can join an authorized network. A failed search never creates a new one. With one discovery center blocked, 66 of 4,096 single-unit starts missed an existing sponsor. Auto created 66 unintended networks. Extend waited in all 66 cases.
- **New network + Peer** establishes a separate authority and requests a direct adjacency. The 18-byte B4 hint carries two advisory bits for sponsorship and peering. Approval, timing, credentials and durable readback are separate prerequisites. Unknown or conflicting identities need resolution before traffic flows.

Simultaneous Auto starts in one footprint can split a network. With eight cold founders, four 40-second contention blocks left multiple winners in 744/4,096 trials. Eight blocks reduced that to 35/4,096. Even eight blocks left 1,785/4,096 split starts with 16 founders. **Select one founder** instead of extending every boot timer. These trials measure provisional winners. The expansion runs below start with one authorized founder per intended network.

During expansion, accelerate only the current sponsor to one public opportunity per 40 seconds for up to ten minutes. Other sites use one per 200 seconds. In four neighboring six-site towns, counting all DMs from the first second of deployment, the sponsor policy confirmed **91.36%** in the first hour. Accelerating every site achieved 80.03% and leaving all sites quiet achieved 78.72%. Nearby public visits can collide.

## How far can one network grow?

Each placement uses one radio per tower, eight access positions and four bidirectional backhaul rounds per beat. The installer checks two-hop conflicts, keeps live assignments and tries another eligible parent on a blocked route. The town grows from three branches with extra neighboring signals. The survey uses full conflict information unless a test explicitly hides it.

| Town sites requested | Complete installations | Mean installed | Mean time to last admitted site |
|---:|---:|---:|---:|
| 4 | 128/128 | 4.00 | 3m 53s |
| 8 | 128/128 | 8.00 | 11m 55s |
| 12 | 116/128 | 11.91 | 20m 46s |
| 16 | 113/128 | 15.88 | 30m 53s |
| 24 | 82/128 | 23.53 | 51m 13s |

The clock starts when the founder is ready. Incomplete runs count through their last successful installation. The horizon is two hours. A complete two-hop view is optimistic. At 24 sites with the original parent fixed, mixed-load DM confirmation fell from 94.42% with that view to 81.85% when 10% of indirect conflicts were hidden and 17.10% with direct neighbors alone. Require evidence of safe reuse at both ends.

### Same demand across seven layouts

The following traffic runs count **every intended endpoint**, including sites that could not join. DMs require a return receipt within 180 seconds, group copies count per listener within 60 seconds and samples and alerts count arrival at the network root within 180 seconds. Traffic begins after commissioning. Each row requests 24 sites in one private network.

| Layout | Installed, mean of 128 | DM receipts | Group | Samples | Main limit |
|---|---:|---:|---:|---:|---|
| Town | 23.53 | 97.34% | 96.64% | 88.75% | Late additions and root load |
| Two-way road | 24.00 | 84.79% | 53.06% | 22.84% | Long return paths and traffic converging at the center |
| Dense event | 8.00 | 17.22% | 10.13% | 33.33% | All sites hear each other |
| Exposed ridge | 7.96 | 17.08% | 10.06% | 33.33% | Common hilltop and few parent choices |
| Scattered homes | 15.28 | 48.43% | 40.84% | 62.91% | Missing paths and local contention |
| Two isolated streets | 12.00 | 31.80% | 23.65% | 50.00% | No authorized crossing |
| Village and pass | 8.00 | 17.22% | 10.13% | 33.33% | The village fills before the pass opens |

Installing both pass towers first lifted mean valley placement to 22.92/24. None of those 128 placements reached all 24. On the road, 55,281 of 55,296 DMs arrived, yet only 46,884 receipts returned in time. The sender cannot rely on arrival alone.

## Several adjacent private networks

Direct means **one network boundary**. Internal paths can have several radio hops. If A peers with B and B peers with C, A cannot reach C through B. Only explicitly approved DMs and their receipts can cross. The [current routing policy](../../tools/loracell_private.py) keeps private prefixes out of managed paths and denies default routes, transit and generic service import for private networks. This does not grant management authority or implement credential provisioning in firmware.

In the four-town chain, one predetermined border pair per adjacency yielded **0/48** usable links because the selected sites were already committed. Allowing up to four fixed candidates on each side found **48/48**. Selecting alternate authorized parents also helped moving towers. With six moving sites, holding them to one candidate gave 90.92% confirmation. Trying a free alternate restored all 55,296 receipts and completed 1,920/1,920 moves. The longest successful interruption was 40 seconds.

| 24 sites in total | DM receipts | Delivered in 10s | Group | Samples | Alerts | Runs meeting both DM and group targets |
|---|---:|---:|---:|---:|---:|---:|
| Four towns of six, fixed | 100% | 37.90% | 99.85% | 99.96% | 100% | 16/16 |
| Same, six moving leaves | 100% | 35.41% | 99.61% | 99.96% | 100% | 13/16 |
| Eight towns of three, six moving leaves | 100% | 43.02% | 99.88% | 99.998% | 100% | 16/16 |
| Four towns, six moving leaves, busy | 90.69% | 17.94% | 69.64% | 54.54% | 99.21% | 0/16 |

Targets are 99.9% confirmed DMs and 99% group listeners in each run. In the moving four-town case, 11,065 of 55,296 DMs crossed a boundary. Only 13,770/13,824 group copies arrived. Shorter networks also reduce the size of local groups and the distance to each collector. None of these chains offers end-to-end transit through a third network.

- **Hubs concentrate demand.** With fixed sites, four equal networks in a star confirmed 99.86% of DMs. Eight achieved 94.96% despite all 112 direct adjacencies opening across 16 trials. Twelve achieved 87.57%, with just 96 of 176 adjacencies. An uneven 12-site hub plus seven smaller neighbors opened 66/112 and confirmed 91.59%.
- **Fixed is the default.** On the same six moving leaves, reducing loss detection from 30 to 15 seconds improved group delivery from 98.76% to 99.61%. Both returned every DM receipt. Motion alternates a leaf between two areas every three minutes. It does not model moving backbone relays or vehicle speed.
- **Outages still hurt.** In four fixed towns, removing one central founder for 30 seconds every 90 seconds over 15 minutes left 99.98% confirmed. A continuous 15-minute outage dropped it to 94.90%, with 94.44% of alerts reaching their own collector. Queues survive these outages.
- **Bursts move the bottleneck.** The four-town sensor storm retained 99.99% DM confirmation and all alerts but delivered just 60.11% of routine samples. Protecting priority traffic does not create additional backhaul.

## Reproduce

Use Python 3.11 and a host C compiler. Keep assertions enabled. The final two commands include the [gateway comparison](gateways.md) and write summary tables next to the raw runs.

```sh
mkdir -p artifacts/local
d=$(mktemp -d artifacts/local/region1.XXXXXXXX)
python3.11 -B tools/simulate.py region1 "$d/formation.csv" --suite formation --runs 4096
python3.11 -B tools/simulate.py region1 "$d/places.csv" --suite placement --runs 128 --workers 4
python3.11 -B tools/simulate.py region1 "$d/run.csv" --suite field --runs 16 --workers 5
python3.11 -B tools/simulate.py region1-upgrade "$d/upgrade" --workers 5
python3.11 -B tools/loracell_region1_report.py "$d" "$d/summary"
```

Compare the five summary CSVs with the [reviewed tables](data/).
The [formation counts](data/formation.csv) and [three-site results](data/hub-summary.csv)
come directly from `formation.csv` and `upgrade/hub-summary.csv`. The two-extension
rows use `link3` with co-site blocking. To reproduce the earlier isolated and
adjacent schedules, run `region1-upgrade` with `--compare-early` in a separate
output directory. That flag selects the historical comparison.

For one quick case, run `python3.11 -B tools/simulate.py region1 trial.csv --sites 24 --nets 4 --mobile 25 --plan flex` with a fresh output path. Add `--growth` to score during installation. Use `--topology star` or `--topology fringe` to concentrate traffic.

## What the simulator measures

- Seeds begin at 61305. There are 60 formation cases, 74 placement cases and 199 traffic cases. Each traffic seed offers an hour of demand plus a three-minute drain. Mixed load per site is 144 DMs, 240 samples, 12 group posts and 12 alerts per hour. Busy raises those counts to 360, 480, 24 and 24. Storm uses 1,200 samples with 40% concentrated in two minutes, 144 DMs, 12 posts and 24 alerts. DM destinations are 30% local, 20% adjacent where possible and otherwise on the home network. Each group reaches up to three other cells on its own network.
- Admission and 192-entry directed queues use host-compiled controller functions. The Python service model schedules a 200 ms grant, three 300 ms client uplinks, four pairs of 400 ms backhaul turns, a 400 ms downlink and a 300 ms management tail. Control alternates full and compact frames. Radio frames include a 30 ms guard allowance. Center reuse, simultaneous erasures of packed frames, reverse acknowledgements and retry deadlines are modeled. The channel model uses synthetic 4% or 10% frame losses plus conflicts, with ideal knowledge of some reception outcomes.
- Growth reserves each required commissioning turn before replaying service. Management loss is sampled separately. Starts assume a valid clock and trusted authorization. Mobile fractions apply only to eligible leaves. Placement knows the physical conflict graph except where explicitly degraded. Independent private networks exchange traffic only with immediate neighbors. Correlated terrain fades, real Wi-Fi discovery, power-loss persistence, hardware RAM and field certificates remain unmeasured.

Simulation data © 2027 Jonathan Yantis, CC BY 4.0. Code and documentation MIT.
