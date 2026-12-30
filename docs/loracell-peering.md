# LoraCell 1G regional identity and visiting service

Design review and separate offline experiments by Jonathan Yantis. The
[existing comparison](qk-cell-v1.md), radio formats, device targets and
simulators are unchanged. No compatibility gateway is involved.

## What already exists

The [addressing proposal](qk-cell.md#registration-and-renewal) distinguishes
the serving cell, an **eight-bit client alias** scoped to that cell and lease
generation, a stable home identity and the lane used for airtime. All 256
alias values are available in that proposal. The [packed scheduler](qk-simplify.md)
uses 7, 6 and 5 bits for SR, MR and LR **seat selectors** in grants. Keep
these independent. A lane, alias or seat number alone never grants access.

The [existing occupancy plan](qk-cell-load.md) counts sleeping clients
toward seats. A credential without a current assignment does not use a seat.

| Cell | Resident plan | Extra visitors | Service ceiling | Reserved for recovery | Layout |
|---|---:|---:|---:|---:|---:|
| SR | 96 | 16 | 112 | 16 | 128 |
| MR | 48 | 8 | 56 | 8 | 64 |
| LR | 24 | 4 | 28 | 4 | 32 |
| Frozen 6 SR, 12 MR, 6 LR | 1,296 | 216 | 1,512 | 216 | 1,728 |

These are scheduling numbers. The [latest messaging experiment](loracell-recovery.md)
has 416 residents at 24 sites, comprising four MR hubs with 48 each,
four busy SR towns with 24 each, and 16 quiet SR sites with eight each.
The [assigned town schedule](loracell-cadence.md) fills its 24 full-rate
ranks. A spare numeric alias cannot give it a 25th rank.

Existing [mobility work](qk-mobility.md) preserves the home seat, gates
new admissions, requires fresh verified timing and authorization, and
examines reissuing missing work after handoff. The [routing proposal](qk-sharing.md)
uses mapped route handles and stable IDs. None of these establishes a
fixed LoraCell network-wide client count or an allocated inter-operator
prefix space. Preserve these rules and any underlying QK discovery and
trust identifiers.

## Proposed names for review

| Scope | Representation to test | Meaning |
|---|---|---|
| Peering region | One coordinated prefix registry and trust context | Administrative scope. No geographical level added to data frames. |
| Network | 9 bits, 0–511 | One operator routing domain within that registry. Includes the local domain. |
| Tower or serving cell | 8 bits, 0–255 within the serving network | One logical access cell. A second access cell at the same site gets a different ID. A backhaul radio adds none. |
| Home client | 15 bits, 1–32,767, zero reserved | Stable within the home network. Independent of tower, physical site, temporary alias and radio. |
| Current attachment | Existing 8-bit alias, authenticated cell context and lease generation | Transient. Change on handoff. Keep the existing packed seat selectors. |

For example, home **34 / 1207** may be served by network **17**, cell
**19**, alias **96**. Its home operator maps 1207 to the current serving
network, cell and generation. The host maps that binding to its own alias.
A return to the home network changes the binding, never the stable address.
The home tower is registry metadata. Using its ID as a permanent part of
the client's name would make tower retirement harder.

A local registry lookup uses two bytes. A visiting identity packs
`(home_prefix << 15) | home_client` in three bytes, big endian. The
authenticated record type determines the length. The fixture tests every
prefix, including zero. A purely local packet needs no prefix. A home
resident sending to a traveler can keep using the traveler's home address.
A first remote lookup or a binding cache miss needs the foreign context too.
After setup the existing route handle can carry that association in either
direction. Never silently treat an unknown handle as local.

**512 networks in total** means 511 other domains and at most 16,776,704
distinct home references across the registry. For **512 other networks**
the alternate test uses 10 network bits and 14 home-client bits, with a
512-peer administrative cap and 16,383 home IDs per network. Both use
three bytes. Choose a single format before deployment. Do not infer it
from a received bit pattern. A prefix collision between independent
registries requires coordinated assignment before peering. Do not treat
a numeric prefix as a credential or pin discovery to a provisioned network.

Even 256 all-SR logical cells under the mixed occupancy rules would plan
for 24,576 residents and 4,096 additional visitors. That arithmetic assumes
the necessary radio, channel and route capacity. No experiment here validates
that many cells. Keep home state at the home service and only active bindings
on serving towers. A 512-bit membership mask is 64 bytes, excluding keys,
policies and routes. Do not send a directory or one heartbeat per agreement.

### Cost of the prefix

The [entry test](../tools/loracell_peering_entry.py) prices a 49-byte extended
request replacing a 48-byte request. At the modeled SF8 both round to
52.352 ms. At SF9 the extra byte would cost 6.144 ms. A 216-byte parcel
with a 24-byte protected envelope can hold four 48-byte objects. Adding
even **one** byte to every full object reduces that to three. Keep extended
names in setup, refresh and route resolution. This assumes the established
handle and its authenticated context fit the existing allocation. There is
no new wire serialization or cryptographic execution result here.

## Bilateral policy

* Discover candidates locally, verify independent PPS and current grants,
  and check the authorized operator relationship before any application TX.
  Keep the device credential at home. Require a fresh authorized session
  after a context change. Stale credentials, route failure or unverified
  bindings cannot open a route. A restart needs fresh authority and
  durable generation state.
* Default to closed. Apply the intersection of home export and host import
  rules, in each direction. A guest DM permission covers the visitor and
  correspondents on its home network, with the matching endpoint receipt
  allowed back. No arbitrary resident-to-resident crossing or third-party
  transit. A custody ACK never produces a user confirmation. Keep the
  original message ID, deadline and deduplication state when forwarding.
* Keep all groups local unless a specific home channel is exported, the
  host imports it and a visiting member opted in. Send one branch per
  interested cell and no per-listener receipts. Group names are scoped by
  origin. No automatic chat, district, weather or subscription inheritance.
* Require separate approval for a sensor, rate and collector. Use a host
  collector only when authorized to terminate the data there. Local collection
  earns no credit for delivery back home. No priority elevation. Neighboring
  receivers cannot relay alarms across an operator boundary by default.
* Count outstanding offers against the same visitor pool as active visitors.
  Hold capacity for returns. Deny when service is unavailable. On revocation
  invalidate the local alias and pending work, keep the generation fence,
  and require fresh admission. No slot is reserved for each possible peer.

This borrows the default-deny policy idea in [RFC 8212](https://www.rfc-editor.org/rfc/rfc8212.html#section-3)
and the distinction between routing agreements and endpoint enrollment in
the [LoRa Alliance roaming recommendations](https://lora-alliance.org/wp-content/uploads/2022/01/TR010-1.0.0-LoRaWAN-Roaming-Hub.pdf#page=5).
The simulation implements neither protocol. It represents the effective
agreement directly. It does not exchange policy documents, establish keys
or implement an external routing service.

## Admission stress test

[Admission results](loracell-peering-entry.csv) cover one SR entrance over
30 minutes, 128 trials per scenario. A potential visitor has discovered
the target and stopped using its previous context. The model assumes
compatible RF, authenticated agreements and a reachable home authority
except during a cut. It admits one new intent at most every 30 seconds
and counts a reservation immediately. A failed request backs off 1–5 beats.
Collisions halve the attempt probability down to 1/32. Two empty eligible
windows double it. A full or closed cell gives no new request permission.

One SF9 request/response pair per 10-second beat rotates over scheduled
direct neighbors, with up to four control records per parcel and 3% loss.
A response cannot use the same beat as its request. Model 5% missed
permissions, 10% request and confirmation loss and 6% offer loss. One
local completion leg per beat advances a 64-byte offer, a 32-byte
confirmation or a current grant. Home fences the old generation before
activation. The reference directory tests stale and reused aliases,
withdrawal, scope, expiry and PPS gating. There is no clock distribution
or second serving owner.

| 36 simultaneous visitors, 16 places | Timeout | Filled at 30 min out of 2,048 | Median / p95 from arrival for successes |
|---|---:|---:|---:|
| One active neighbor | 180 s | 2,048 | 460 / 880 s |
| Four | 180 s | 2,048 | 510 / 920 s |
| Eight | 180 s | 2,031 | 750 / 1,470 s |
| Sixteen | 180 s | 0 | No successes |
| Eight | 480 s | 2,048 | 570 / 980 s |
| Sixteen | 480 s | 2,048 | 710 / 1,180 s |

These rows start crowds at 1/32. Everyone competes for a shared opportunity.
The admission timeout applies after a successful request. With 16 active
neighbors the second visit to a peer takes 160 seconds. The remaining
local steps exceed the short deadline even with perfect links. Prefer a
few active neighbors at a border. Idle agreements cost no dedicated turns.
A longer timeout also keeps pending seats tied up.

With 36 arrivals, four places and one neighbor, starting at 1/32 instead
of one reduced total request attempts from 7,790 to 1,695 and the
successful p95 from 320 to 280 seconds. Both filled 512 places across the
128 trials, with 4,096 still waiting. For four arrivals that slower opening
increased p95 from 300 to 350 seconds. Use it only under crowd pressure.
A five-minute cut starting six minutes in withdrew 505 active bindings.
All 512 places were occupied again by the end. This may include different
visitors. A closed entrance saw zero transmissions.

This isolates scheduling and ownership under pressure. It assumes spare
control opportunities and instantaneous boundary withdrawal. It excludes
discovery time, background collisions, local route delay, security execution
and existing signed grant airtime. Its join times are optimistic. They are
separate from the following steady-state service results.

## Packet-level service after admission

The [separate experiment](../tools/loracell_peering.py) divides the existing
24-site fixture into one 18-site host and a six-site home network. It
retains all 416 resident clients, independent tower PPS, 30 ms guards,
local Wi-Fi only, scheduled LoRa feeder and backbone turns, the SF10
downlinks and the [feedback policy](loracell-recovery.md). The four
extra radios in the 28-radio configuration are at the hubs. No extra
border radios, WAN links, direct client paths or timing transfers are added.

Each of eight seeds runs on a mountaintop star, valley line and linked-town
ring. Each trial replays four hours and scores the middle two hours. Native
offered demand averages 8,443.5 planned DMs/h. Cross-border resident pairs
are reassigned to a different site inside the origin's network. Keep group
traffic local by origin and host weather local. Thus the control is the
same two-operator split without guests. Its traffic differs from the earlier
single-network study. The control still pays for scheduled empty status
on the installed border links. No application records cross in that case.

**192 potential visitors** come from the home operator. Each of twelve quiet
host SR cells admits zero, one, four, eight or sixteen extra clients. No
visitor uses a busy town rank or displaces a resident. The site selector
uses free simulated positions under the old scheduler. The home registry
and space to return are assumed. These are additional clients, already
admitted for the steady-state test. Limits on active guests are independent
of the number of operators. Never multiply a seat cap by the number of peers.

Each admitted visitor adds two six-message conversations with a home resident
per hour, one started in each direction. Each reply requires receipt at the
previous destination followed by a 5–90 second human delay. All six planned
DMs count even if some replies never start. A confirmation requires a receipt
back at the sender within an hour of the opener. Reports use their own 180 s
expiry on the trunk. An exported home group reaches a quarter of visitors,
one per four guest ranks at each cell, and uses ordinary group service.
Guest listener reach counts decodes by run end. No sensor or group receipt
is generated. The border records are checked against the simulated service
permissions. The route registry and session mapping are assumed established.
These tests do not move an active user mid-conversation or measure application
delivery during a network partition.

### Visitor DMs and receipts only

Each row covers 24 trials, 405,288 planned resident DMs and 399,360
resident readings. A joint pass requires each population independently
to confirm at least 99% of planned messages in a run.

| Radios | Guests | Extra DMs/h | Resident confirmed | Guest confirmed | Guest ≤10 s | Guest ≤60 s | Resident readings | Joint passes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 24 | 0 | 0 | 99.16% | — | — | — | 98.29% | — |
| 24 | 12 | 144 | 99.16% | 99.86% | 4.08% | 66.87% | 98.28% | 17/24 |
| 24 | 48 | 576 | 99.13% | 99.41% | 3.52% | 60.81% | 98.16% | 12/24 |
| 24 | 96 | 1,152 | 99.03% | 98.99% | 2.61% | 52.61% | 98.05% | 11/24 |
| 24 | 192 | 2,304 | 97.43% | 89.47% | 1.18% | 30.37% | 97.67% | 0/24 |
| 28 | 0 | 0 | 99.26% | — | — | — | 98.37% | — |
| 28 | 12 | 144 | 99.23% | 99.96% | 7.90% | 79.99% | 98.35% | 18/24 |
| 28 | 48 | 576 | 99.20% | 99.65% | 7.31% | 76.04% | 98.32% | 14/24 |
| 28 | 96 | 1,152 | 99.16% | 99.30% | 6.43% | 72.17% | 98.20% | 11/24 |
| 28 | 192 | 2,304 | 98.85% | 96.87% | 4.55% | 66.23% | 97.92% | 0/24 |

With four guests per eligible site, 24 radios confirmed 27,485 of 27,648
guest DMs, with the guest population passing 18 of 24 trials. Residents
passed 17, the same count as the closed control. With 28 radios the guest
count was 27,551 of 27,648 and 20 passes. Residents passed 18, also matching
their control. A matched count does not imply the same trials passed.
The cross-border links used 202 and 315 aggregate TX seconds per replay
hour, respectively, including status and retries. Their closed controls
both used about 16 seconds. This measures all transmitters on those links.

Eight guests per site exposed a difference between the topologies.
On 24 radios, resident / guest confirmation was 98.92% / 98.58% on
the star, 99.07% / 99.17% on the line and 99.10% / 99.23% on the ring.
On 28 radios all three pooled percentages exceeded 99% for each population.
Only 11 of 24 trials passed for both populations simultaneously. At all
sixteen guest positions, neither radio layout had any joint passes.

### Specific channel and collector exceptions

The selective cases add 12 reporting visitors at 20 readings/h each and
12 guest subscribers to one home channel. These are the same 12 visitors.
All 4,356 destination-cell branches arrived for 363 home posts in each
selective row. The application receives no per-member proof.

| Radios | Approved sensor destination | Guest readings collected | Guest listener decodes | Guest DM confirmations |
|---|---|---:|---:|---:|
| 24 | Home hub | 9,645 / 11,520 (83.72%) | 4,353 / 4,356 | 99.46% |
| 24 | Host district collector | 10,773 / 11,520 (93.52%) | 4,355 / 4,356 | 99.41% |
| 28 | Home hub | 10,792 / 11,520 (93.68%) | 4,356 / 4,356 | 99.66% |
| 28 | Host district collector | 10,813 / 11,520 (93.86%) | 4,356 / 4,356 | 99.57% |

The bulk sensitivity admits 192 guests and permits every visitor to send
20 samples/h home. It also adds 48 group listeners. Only 53,129 / 184,320
visitor readings arrived on 24 radios (28.82%). On 28 radios 165,862
arrived (89.99%). This is routine service, with no delivery receipt.
Do not automatically export a traveling sensor's stream.

**Trial recommendation.** Keep foreign service disabled until bilateral
authorization. Begin with one guest per eligible quiet SR cell on a loaded
path. Try four where the operator can tolerate longer delays and has
observed acceptable resident performance. Retain the existing occupancy
limits above those policy caps. Use direct routes, a small number of active
neighbor appointments, optional group and collector allowlists, and the
existing signed wait signal. No claim of 99% service in every run is
warranted. This study does not establish a safe automatic admission
threshold or measure hundreds of simultaneous operators.

## Reproduce

The [raw trials](loracell-peering-seeds.csv) and [pooled data by route](loracell-peering.csv)
retain all counts. The admission experiment is separate. Use Python 3.11
from the project root. Adjust workers to the host. Code and document use MIT.
Original CSV data by Jonathan Yantis under CC BY 4.0.

```sh
python3.11 -B tools/loracell_peering.py --workers 12 > docs/loracell-peering-seeds.csv
python3.11 -B tools/loracell_peering_report.py > docs/loracell-peering.csv
python3.11 -B tools/loracell_peering_entry.py > docs/loracell-peering-entry.csv
python3.11 -B -m unittest discover -s tools -p 'test_loracell_peering.py'
shasum -a 256 -c docs/qk-cell-v1.sha256
```
