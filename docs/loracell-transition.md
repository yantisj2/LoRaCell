# LoRaCell 2G (TDMA) · Migrating 24 sites through shared chat gateways

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

**Start around 5,600 planned conversation DMs per hour across the region.**
With all four gateways connected and half the chat users upgraded, that
means about **3,400 DMs/h offered to the gateways, 3,137 actually sent and
3,041 delivered**. The other DMs stay local to an old network or use
LoRaCell end to end. This is a planning point for this layout and traffic
mix. It includes no promise about an individual radio or an installed site.

[Migration results](loracell-transition.csv) · [Midpoint results](loracell-transition-midpoints.csv)
· [Fresh runs](loracell-transition-check.csv) · [Simulation](../tools/loracell_transition.py)
· [Gateway addressing and trust](loracell-gateway.md)

## How much can the gateways carry?

These runs move all eligible cross-area legacy conversations onto the new
backbone from day one. The table shows **50% chat adoption**. The units are
unique planned or delivered messages per hour across four gateways. A
legacy-to-legacy conversation using two gateways counts once. A missing
message stops its replies, which is why fewer messages start than were planned.

| Total planned | Gateway planned | Sent | Delivered | Native confirmed | Runs above 99% | Worst native run | Sensor collection | Regional within 60 s | Shared group within 60 s |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5,609 | 3,387 | 3,137 | 3,041 | 99.95% | 16/16 | 99.77% | 98.86% | 95.26% | 93.19% |
| 6,288 | 3,827 | 3,543 | 3,434 | 99.82% | 7/8 | 98.67% | 98.86% | 95.45% | 92.50% |
| 6,993 | 4,260 | 3,946 | 3,826 | 99.88% | 16/16 | 99.01% | 98.87% | 93.32% | 93.76% |
| 7,710 | 4,680 | 4,325 | 4,189 | 99.75% | 7/8 | 98.62% | 98.84% | 94.80% | 92.30% |
| 8,444 | 5,129 | 4,733 | 4,585 | 99.85% | 15/16 | 98.60% | 98.81% | 93.99% | 92.58% |
| 9,822 | 5,984 | 5,501 | 5,321 | 99.62% | 7/8 | 98.45% | 98.62% | 92.16% | 91.02% |
| 11,214 | 6,815 | 6,236 | 6,017 | 99.48% | 7/8 | 97.66% | 98.02% | 91.53% | 91.39% |

At roughly 5,600 total DMs/h, all eight original runs at **each** tested
adoption stage with native traffic exceeded 99% native confirmation. The
additional eight midpoint runs also passed. Routine collection at the
midpoint fell 0.067 percentage points against the matched control. All
6,144 alarms arrived within three minutes. Regional group delivery reached
20,573 of 20,580 intended recipients by expiry, with a 0.87 point cost
within one minute. Even here the shared event group reached only 93.19%
by one minute. A 99% group objective would require more work.

**No tested midpoint passed every protection check in every run.**
At the lowest midpoint load, all 16 runs cleared the native target but
only 9 of 16 passed every check individually. Under the phased plan,
5 of 8 passed all checks at the equivalent load. The worst phased run
lost 3.23 points of timely regional reach. In a two-hour sample, one
extra missed alarm out of 384 changes the rate by 0.26 points. Use
the planning point for average demand and check local peaks separately.

**The 7,000 to 7,700 range is conditional.** When all routes moved first,
the original averages passed the checks throughout migration. At roughly 7,000, one 25% adoption
run returned 97.62% native confirmations. At the midpoint the additional
eight runs lost 2.21 points of timely regional chat versus 1.50 points in
the original eight. The combined loss was 1.86 points. Averages hide
local bursts and small early native populations. These trials do not
locate a sharp threshold between neighboring loads.

**The 8,444 midpoint is a stress result.** Of 64,800 planned native DMs,
64,704 returned proof. The paired control reached 99.96%. Only 51.15%
of planned native DMs arrived in ten seconds. Of 4,414 mixed DMs/h between
one legacy and one LoRaCell user, 4,110 started and 3,995 arrived. That is
97.21% of started messages and 90.50% of the planned conversation. Only
91.02% of requested gateway reports across mixed and two-gateway DMs
returned in three minutes. One of 6,144 alarms missed the deadline.
Regional group reach was 99.97% by expiry and 93.99% in a minute.

## Where the load moves

![Planned messages by participant type during distributed migration](loracell-transition.svg)

The chart uses the same eight traffic patterns at every step, averaging
8,441 DMs/h. The larger 8,444 midpoint sample above includes eight
additional patterns. In the chart, 176 of the 352 chat identities have
migrated at halfway. Only 2,016 DMs/h have *both* endpoints native.
4,434 cross between protocols, 722 connect two old networks through
LoRaCell and 1,270 stay on a legacy channel. Rounding is independent.

### Let operators move existing routes gradually

The second rollout keeps the legacy backbone in service. Each remaining
cross-area legacy pair opts in with probability equal to the fraction of
users migrated. A stable ordering keeps both directions together and
never sends a pair back to the incumbent. Mixed pairs always use the
gateway. At 0% the LoRaCell backbone has **zero chat DMs** from this
workload. Independent native services are already running.

| Chat users on LoRaCell | Native DMs/h | Gateway DMs/h if all routes move first | Gateway DMs/h if phased | Phased delivered/h | Native confirmed if phased | Regional by 60 s if phased |
|---:|---:|---:|---:|---:|---:|---:|
| 0% | 0 | 2,828 | 0 | 0 | — | 95.46% |
| 10% | 64 | 3,812 | 1,761 | 1,562 | 100% | 95.50% |
| 25% | 462 | 4,894 | 3,701 | 3,304 | 99.70% | 95.54% |
| 50% | 2,016 | 5,156 | 4,799 | 4,307 | 99.77% | 93.55% |
| 75% | 4,703 | 3,469 | 3,416 | 3,086 | 99.71% | 91.16% |
| 90% | 6,817 | 1,592 | 1,589 | 1,450 | 99.66% | 90.42% |
| 100% | 8,441 | 0 | 0 | 0 | 99.56% | 90.01% |

Both rollouts end at the same 100% run. At 10% adoption the phased
rollout reduces planned gateway traffic by 54%. The extra aggregate
LoRa relay transmit time falls from 880 to 429 seconds per hour across
the network. At 50% the reduction in gateway DMs is only 7%. At 75%
the phased rollout still loses 2.20 points of timely regional delivery.
It improves early deployment and leaves the late access problem in place.

The lower-load phased runs show where to start. At **5,625 total DMs/h**
all sampled stages passed the pooled protection checks, with every native run
above 99%. Halfway through, 3,162 gateway DMs/h were planned, 2,938
started and 2,852 arrived. Native confirmation was 99.95%, routine
collection 98.81% and timely regional reach 95.47%. The shared event
group reached 92.24% of its listeners in one minute.

At **6,990 total DMs/h**, the phased midpoint had 3,951 planned and
3,559 delivered gateway DMs/h. Native confirmation was 99.85%, but
regional reach within one minute lost 2.016 points. At 25% adoption the
weakest native run fell to 96.12%. The phased cases used eight seeds at
each load. The extra midpoint checks applied only to moving all routes
first.

At **75% adoption** in the primary distributed rollout, gateway demand
has dropped to 3,469/h. Native confirmation still looks good at 99.67%.
Routine collection falls 0.33 points and regional group reach within one
minute falls 3.02 points, missing both checks. The network carries more
native access traffic at this point. Watch the service outcomes throughout
migration, even after gateway volume starts falling.

**Move frequent correspondents together when feasible.** Migrating the
first two complete hub areas instead of half of each area cut gateway
demand from 5,156 to 1,650/h at the same 50% adoption. Native demand rose
to 5,486/h and confirmation fell from 99.77% to 99.48%. Timely regional
reach fell from 93.20% to 91.04%. At 75% the whole-area plan used 746
gateway DMs/h and passed the relative protection checks. Its absolute
regional reach within a minute was still only 89.48%. The relative
comparison uses a different resident mix for each rollout.

**Bigger buffers alone have limited value.** At 9,822 DMs/h and 50%
adoption the 384-entry history refused 108 records across eight runs.
512 entries removed the refusals, yet routine collection lost 0.255
points. Favoring resident downlinks in the busy 8,441 midpoint also
missed the timely group check. With everyone migrated, confirmation
falls to 98.67% at 9,822 and 95.69% at 11,214 even without gateways.

## Test design and limits

- **Sites.** Four dual-radio MR hubs on a LoRa ring, four single-radio
  SR towns and sixteen single-radio home extenders make 28 native radios.
  Each hub has one additional legacy radio while needed, up to 32 radios.
  Hubs 0 and 2 use MeshCore US and hubs 1 and 3 use Meshtastic MediumFast.
  Each has one shared contact and one local legacy channel. Only co-sited
  devices use Wi-Fi. No Internet path is available. The 0–3 link fails
  for 15 minutes. A preauthorized detour opens after one minute and stays
  available for two minutes after restoration.
- **Workload.** Follow the same 352 chat identities and six-message
  conversations through successive steady states, with uneven demand
  and busy venues. The distributed rollout upgrades a stable sample at
  each site. The area rollout moves one six-site district at a time.
  Provisioning, rekeying and live handoffs are outside the model. Only
  chat adoption varies. The existing 7,040 routine readings, 192 alarms
  and 192 priority DMs per hour, weather and native regional subscriptions
  run from the start. The DM throughput tables count ordinary conversations
  separately from these services.
- **Access and backhaul.** The [compiled controller](loracell-r2.md)
  and [outage model](loracell-outage.md) run alongside the
  [legacy radios](../tools/loracell_compat.py). Both directions use the
  same scheduled access, relay, custody and return opportunities as native
  traffic wherever they traverse LoRaCell. A gateway at a hub enters via
  its local IP link. The test uses 192 records per outgoing neighbor,
  six RX and five TX Wi-Fi buffers, a 3 ms exchange, zero artificial
  post-transfer retention and 0.1% independent local loss. A gateway
  handoff gets one try. Traffic uses the ten-second beat, 30 ms guard,
  60-second schedule and existing weak-client recovery.
- **Legacy RF.** Each area is mutually audible and separate from the
  others. The access model charges half-duplex channel waits, data, ACKs,
  status replies, group copies, client background traffic and advertisements.
  Per-receiver loss is 4% or 12%. Legacy DM sources get up to three
  MeshCore or five Meshtastic attempts. Each gateway legacy transmission
  gets one attempt. The assumed payload is 16 bytes plus addressing and
  service overhead. Adapters supply preapproved routes and normalized
  identities to the shared gateway. The history holds 384 entries for
  five minutes and up to 64 outstanding notices for three minutes.
- **Incumbent traffic.** A legacy pair outside the phased service contributes
  background data and ACK attempts at each legacy edge, allowing five
  seconds between edges and adding one beat per planned exchange to the
  original reply delays. All six exchanges contribute pressure. These
  paths have no modeled route, delivery or proof across the incumbent
  backbone. They appear as `incumbent_h` in total demand and contribute
  no LoRaCell throughput. The test assumes operators can retain that
  service during migration.
- **Receipts.** A DM is delivered when the far client gets it. Only that
  reception releases the next reply. An ACK from a gateway proves one
  hop. A native confirmation requires a recipient proof returned to the
  sender by one hour after the opener, counting blocked replies against
  the total. Approximately one quarter of mixed and two-gateway messages
  request a status report. This is a trusted message bridge which can
  read translated text. Its optional reports do not provide end-to-end
  native proof.
- **Groups.** The shared event group workload migrates senders and
  subscribers together, with 48 posts/h, 21 intended listeners per post,
  up to one gateway broadcast per participating area and no listener
  receipts. The separate native regional service stays active throughout.
  Percentages count intended listener deliveries. The shared group score
  is absolute. Only the native regional service has matched controls.
- **Controls.** A matched gateway-off run holds native conversations,
  priority traffic, telemetry and native groups fixed. It retains native
  event senders for native listeners. Full adoption also checks against
  the saved outage study where seeds and loads match. The protection
  checks are proposed comparison tolerances. Pooled native confirmation
  must exceed 99%. Relative losses versus control may reach 0.25 percentage
  points each for routine collection, alarms and eventual regional reach,
  and two points for regional reach in 60 seconds. No gateway admission
  refusals are allowed. The run count above 99% concerns native proofs
  alone. The CSV field `all_checks_runs` counts seeds meeting every
  check against their paired controls. Zero native conversations leave
  confirmation undefined.
- **Scope.** Each run covers four simulated hours. The middle two score
  messages and sensors. Airtime is summed across radios over all four
  hours. These are repeated modeled workloads with shared seeds. Neither
  device interoperability nor over-the-air capacity has been measured.
  The model assumes usable frequency separation and adequate local RF
  isolation. It excludes neighboring legacy floods, provisioning storms,
  severe interference and full backbone partitions. The C queue and
  local transfer scheduler run on the host. Gateway logic and RF are
  simulated. No firmware, cryptographic exchange or target memory test
  is part of this experiment.

## Reproduce the study

The [main trials](loracell-transition-seeds.csv) contain 784 runs including
controls and alternative policies. The [additional trials](loracell-transition-check-seeds.csv)
contain 48 runs with eight other traffic seeds for three midpoint loads.
The [report generator](../tools/loracell_transition_report.py) pools message
counts and verifies matched inputs. Run from the project root with Python
3.11 and a C11 compiler. Regenerating the entire study takes several minutes.

```sh
python3.11 -B -m unittest discover -s tools -p 'test_loracell_transition.py'
out=$(mktemp -d)
python3.11 -B tools/loracell_transition.py --study --workers 8 > "$out/runs.csv"
python3.11 -B tools/loracell_transition_report.py "$out/runs.csv" \
  --combined "$out/ordered.csv" --chart "$out/transition.svg" > "$out/summary.csv"
python3.11 -B tools/loracell_transition.py --levels event ten plus --shares 50 \
  --seeds 61374 61378 61388 61393 61395 61404 61413 61428 --workers 8 > "$out/new.csv"
python3.11 -B tools/loracell_transition_report.py "$out/new.csv" \
  --combined "$out/check-ordered.csv" > "$out/check.csv"
python3.11 -B tools/loracell_transition_report.py --midpoints \
  "$out/runs.csv" "$out/new.csv" > "$out/midpoints.csv"
cmp "$out/ordered.csv" docs/loracell-transition-seeds.csv
cmp "$out/summary.csv" docs/loracell-transition.csv
cmp "$out/transition.svg" docs/loracell-transition.svg
cmp "$out/check-ordered.csv" docs/loracell-transition-check-seeds.csv
cmp "$out/check.csv" docs/loracell-transition-check.csv
cmp "$out/midpoints.csv" docs/loracell-transition-midpoints.csv
```

Jonathan Yantis · Code and documentation MIT · Simulation data and chart CC BY 4.0
