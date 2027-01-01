# LoRaCell 2G (TDMA) · Ad hoc networks

**Region 1 · Five-second QK-TDMA · Simulator results**

Start with one fixed tower. Add sites for coverage, then add a radio
where access and backhaul compete for time. A small network can form
without a controller or internet connection. These are modeled operating
modes. Field interoperability still needs testing.

[Operator datasheet](DATASHEET.md) · [Run the simulator](docs/region1/region1.md#reproduce) · [Gateway tests](docs/region1/gateways.md)

[Customize an offline auto-mesh test](docs/loracell-core/auto-mesh.md)
with Astra or from the command line. Try your site count and traffic load
before comparing the larger studies below.

## Start a private network

1. **Choose one founder.** Auto listens for five minutes. If no sponsor
   is heard and creation is allowed, it selects a locally unused network
   number in Region 1 and keeps the network credentials. Give fixed
   towers a PPS timing source.
2. **Use Extend on the next tower.** It waits for an authorized sponsor
   and a free schedule. Keep it near a working site during setup. A public
   discovery packet advertises policy. Admission still requires approval.
3. **Keep fixed sites stable.** Enable mobile mode on changing branches.
   Use local Wi-Fi for radios at the same tower and LoRa between sites.
   Each new tower needs an available access slot and a path back.

Why one founder? With one discovery channel blocked, Auto started a
second network in 66 of 4,096 trials. Extend waited in all 66 cases.

## How far does one radio per tower go?

In a simulated town, **all eight towers joined in 128 of 128 layouts**.
At 12 sites that fell to 116/128, at 16 to 113/128 and at 24 to 82/128.
Survey the busiest links before expanding beyond eight in similar terrain.

| Mixed traffic | DM receipts | Group reach | Sensors |
|---|---:|---:|---:|
| One town, 8 fixed | 100% | 100% | 100% |
| One road, 24 fixed | 84.79% | 53.06% | 22.84% |
| Four towns of 6, fixed | 100% | 99.85% | 99.96% |
| Same, 6 mobile sites | 100% | 99.61% | 99.96% |

Each of 16 one-hour runs offered 144 DMs, 12 posts, 240 reports and
12 alerts per requested site. Results include unserved sites. DMs need
a receipt back at the sender by 180 s. Group reach counts intended
listeners by 60 s. Sensors count arrivals at the network root by 180 s.

On the road, **55,281 of 55,296 DMs arrived but only 46,884 receipts
returned in time**. In four towns with mobile branches all 55,296
returned. Only 35.41% of DMs arrived in 10 s. Under heavier traffic,
receipts fell to 90.69%.

Use **New network + Peer** for an independently run town. Allow several
fixed border candidates. Private peering carries approved DMs and their
receipts across one network boundary. A–B and B–C do not enable A–C
transit. Local groups and sensors stay local.

[Formation](docs/region1/data/formation.csv) · [Placement](docs/region1/data/places.csv) · [Traffic and failures](docs/region1/data/run.csv)

## Keep MeshCore or Meshtastic handsets

Pair gateways on distinct coverage areas with the same authorized
service. Keep each existing channel on a dedicated radio. A single
gateway stays listen-only. Two matching gateways can carry legacy
frames over a best-effort LoRaCell link. MeshCore and Meshtastic need
separate radios and subscriptions. The tunnel does no translation.

**Start with two radios at each end.** In an isolated-radio test at
1,154 cross-site DMs/h, MeshCore receipts rose from 35.02% on the
simulated shared channel to 97.92% over the pair. Meshtastic rose from
47.90% to 86.84%. This comparison uses deliberately saturated networks.

**Add a short-range cell at each end.** The harder test below allows
one radio's transmission to block another receiver at the same site.
Each new cell uses one additional radio away from the gateway.

| Radios per gateway | MeshCore | Meshtastic |
|---|---:|---:|
| 2 · Shared access and trunk | 86.70% | 64.33% |
| 3 · Dedicated trunk | 89.85% | 69.70% |
| 4 · Two trunks | 90.17% | 68.87% |

The figures count legacy receipts within 60 s across four runs per
protocol. The pair test offered 9,231 remote DMs. The extension test
offered 18,663, about 2,333/h. A third radio cleared all 1,074
Meshtastic queue overflows. Check local channel congestion before
buying a fourth.

[Pair results](docs/region1/data/routes.csv) · [Extension results](docs/region1/data/extensions.csv) · [Two services](docs/region1/data/dual.csv)

## Protect sensor traffic across both extensions

The default calendar protects receive windows and separates the inbound
and outbound turns. Gateways wait one beat for feedback and cancel
unneeded copies. A sensor record can use up to three attempts per hop.
Sensors get no end-to-end receipt. Legacy tunnel frames get no retries.

| Three radios per gateway | MeshCore | Meshtastic |
|---|---:|---:|
| Sensor delivery, one attempt | 85.477% | 85.070% |
| Sensor delivery, default | **99.975%** | **99.982%** |
| Legacy receipts, one attempt | 90.248% | 70.626% |
| Legacy receipts, default | 90.198% | 70.258% |

Across 24 additional runs per protocol, each direction cleared 99%
in every run. The default delivered 27,755 and 27,757 of 27,762 reports
within 180 s. All 14,082 native DMs per protocol returned receipts.
The extra protection cost about 12 seconds of gateway transmit time
per hour and 55 or 408 legacy receipts out of 110,640 respectively.

[Validation counters](docs/region1/data/validation-summary.csv) · [Timing, airtime and replay](docs/region1/coordination.md) · [Model limits](docs/region1/region1.md#what-the-simulator-measures)
