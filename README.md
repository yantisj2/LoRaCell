# <img src="sites/loracell/public/icon-192.png" width="34" alt=""> LoRaCell 2G

LoRaCell is a proposed cellular network for messaging and sensors over
LoRa. QK-TDMA schedules client access and backhaul in five-second
service windows. Sites can operate without the internet. Add radios at
a busy site or link existing MeshCore and Meshtastic coverage areas
through matching gateways.

[Ad hoc networks](ADHOCNET.md) · [Operator datasheet](DATASHEET.md) · [Simulator guide](docs/simulator.md) · [2G paper (PDF)](papers/loracell-2g-v1.pdf)

## Capacity at a glance

One access radio serves one cell in these tests. Radios at a site share
local IP. LoRa carries traffic between sites. Each row is a separate
simulation. Rates cannot be added together.

| Scope | Planning figure |
|---|---:|
| Client positions per short / medium / long cell | **128 / 64 / 32** |
| One short-range cell, 24 active clients | **891 DMs/h** |
| Four cells at one site | **3,633 DMs/h** |
| Four cells to a peer, 4 access + 2 backhaul radios per site | **3,627 DMs/h** |
| Four dedicated backhaul links, per direction | **30,008 records/h** |
| Group chat, 103 listeners across 24 sites | **480 posts/h** |
| Regional collection, 56,320 readings offered per hour | **53,592 received/h** |
| ATAK, 48 mobile clients | **1,128 messages/h** |

All three DM loads returned **at least 99.9% of receipts in every
one of eight runs**. The sender must receive confirmation within the
conversation's one-hour lifetime. Group posts reached 99.88% of
intended listeners by expiry. The ATAK rate passed all checks in 16/16
runs, including position and team updates.

Across 24 sites at 2,771 DMs/h, median delivery took **7.7 s**.
Receipts returned for 99.977% of planned messages. One of 24 runs
missed 99.9%. [See the deadlines and tests](DATASHEET.md#messaging).

## Start with a few towers

One fixed founder and seven single-radio extensions joined in all 128
simulated town layouts. A 24-site road admitted every site but returned
only 84.79% of receipts. [Simulate your own layout](docs/loracell-core/auto-mesh.md)
or [draw one online](https://loracell.net/designer.html).

## Supported protocols in the simulator

- **QK-TDMA** schedules direct messages with receipts, multicast groups,
  sensor reports and priority alarms.
- **ATAK** uses an optional [Cursor on Target profile](docs/five-second/README.md)
  for positions, messages and map points. Native companions run against
  simulated links. Android interoperability still needs a bench test.
- **BLE gateways** let phones and sensors [share a LoRa radio](docs/loracell-core/hotspot.md)
  while keeping separate client addresses.
- **MeshCore and Meshtastic** use [dedicated gateway radios](docs/region1/gateways.md)
  to carry each protocol over a scheduled LoRaCell path.

## Try the simulator

Use Python 3.11 on macOS or Linux. Both commands run offline with the
standard library.

```sh
# Run five-second service on 28 radios
python3.11 tools/simulate.py

# Read seven archived comparisons
python3.11 tools/simulate.py --saved
```

Use `make simulate` or `make compare` for the same runs.
The [simulator guide](docs/simulator.md) covers traffic, seeds and CSV
output. Start with the [bench checklist](docs/five-second/bench.md) to
compare the default profile with optional ATAK service.

## Test a single radio link

[Rehearse a field test offline](docs/loracell-core/lab-recipes.md#rehearse-offline)
or [review two-node measurements](docs/two-node-results.md). The HTV4
tower and T096 client test one link. The network capacity figures above
come from simulations.

By default, a T096 loses its test settings on reboot. With
[a visit saved over USB](docs/loracell-core/diagnostics.md#reboot-recovery),
it can resume listening after checking GNSS time. A new authenticated
invitation is required to start another run.

## Where would you add a radio?

At 4,851 DMs/h per site, adding a second backhaul radio to four access
radios raised confirmation from **77.76% to 99.903%**. Three of four runs
cleared 99.9%. At 3,621 DMs/h all four cleared it.
[Compare the radio splits](DATASHEET.md#where-another-radio-helps).

The simulator and controller prototype are available for evaluation.
Hardware capacity and gateway interoperability remain open bench tests.

## Explore the design

- [Operator guide](https://loracell.net/operators.html) · Plan access, backhaul and regional peering.
- [Gateway migration](https://loracell.net/compatibility.html) · Connect a legacy segment.
- [Archived comparisons](https://loracell.net/compare.html) · Review the [earlier 24-site study](docs/loracell-refresh/findings.md).
- [Research and documentation](docs/README.md) · Review the protocol, studies and limitations.
- [Contributing](CONTRIBUTING.md) · Report a reproducible case or test a change.

Code and documentation are [MIT](LICENSE). Papers and original datasets
are [CC BY 4.0](PROVENANCE.md). © 2026–2027 Jonathan Yantis.
