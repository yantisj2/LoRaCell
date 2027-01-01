# LoRaCell 2G (TDMA) operator configuration

**Configuration review · QK-TDMA draft 1**
Read `solo.cfg` first, then compare `ridge-mixed.cfg` with `ridge.cfg` and `ridge-bh1.cfg`. The client address and cell stay the same when the backhaul moves to a second radio. Each block is the complete startup file for one board. The offline checker reads these blocks directly. A full device CLI remains future work.

Use `shutdown` and `no shutdown` under `interface lora0` or
`interface tower-wifi` to suspend and restore the configured interface.
A shutdown preserves the role, cell and slot assignments. Ethernet and
cellular placeholders stay down. See [changing interface state](digital-twin.md#change-interface-state)
for the offline editor and W12 readback.

For a managed ATAK network, [private GNSS discovery](private-discovery.md)
can replace public announcements in the simulator. It requires a common
network profile on every board. Leave it unset for ordinary discovery.

| Review in order | Plan files | Design choice |
|---|---|---|
| [First tower](#first-tower) | `solo`, `mixed` | Start standalone, then add a neighboring tower and a second directory copy. |
| [Tower Wi-Fi](#tower-wi-fi) | `dedicated` | Split access and backhaul at each site. Tower Wi-Fi stays local. |
| [Coverage](#coverage-with-few-boards) | `coverage` | Connect an LR cell and a home extender to an MR hub. |
| [Channel plan](#eight-access-slots) | `double`, `dense`, `fast`, `parallel`, `maximum` | Schedule more turns on a link or add radios. |
| [Directory and SD](#directory-and-sd) | `local-copy`, `onboard-sd`, `controllers` | Place the two copies on radios or IP-only boards. Both holders need SD above 1,024 clients. |
| [Compatibility](#gateways) | `gateways` | Attach a MeshCore radio, a Meshtastic radio and a sensor collector. |
| [Peering](#peering) | `peered` | Authorize roaming and home DMs over two independent border links. |
| [Dial plan](#dial-plan) and [defaults](#operational-defaults) | All | Keep local addresses short. Check admission and service defaults. |

Each plan is a separate example. Choose one plan at a time. A site groups boards. A board has a node ID and at most one LoRa radio in this draft. Only an access radio serves a cell. A client keeps its region, network and home ID across cell changes. Node IDs are unique across a review plan to keep references unambiguous.

[Extract and verify the files](#check-the-files) · [Digital twin and device images](digital-twin.md) · [Simulation and recovery](findings.md) · [Five-second pilot](../five-second/README.md)

## First tower

Ridge serves short-range clients on network 34 in region 5. One signed device profile supplies the node identity, authorized network, operator trust anchors, coordinated radio plan and key references. These examples use fictional IDs. Replace the profile and resolve references during provisioning. A file never contains a password, a per-client secret or a recovery key.

~~~text
! solo.cfg
! One PPS tower. No peer, WAN, Wi-Fi or implicit public enrollment.
version 1
hostname solo
feature loracell
feature directory
!
node-id 101
site-id 1
identity key-ref device
clock source pps
!
interface lora0
  access cell 1 profile sr channel-slot 1
  no shutdown
!
router loracell 5/34
  ! These are defaults. Only the directory owner can enable new claims.
  dial-plan home
  enrollment invite
  reauth days 30
  directory single
  client-limit 1024
  storage flash
~~~

The first boot requires a provisioned identity, a valid schedule and PPS to transmit. A new user needs an invitation by default. The single-directory example has no second copy. Export a protected backup before migrating it.

The file order is version and hostname, features, identity and timing, interfaces, then routing and service policy. Two spaces mark a submode. An unindented command closes the preceding submode. A line starting with `!` is a comment. A complete file replaces a candidate configuration. Omission restores defaults. The reader rejects unknown commands. Interfaces explicitly state whether they are enabled.

### Grow to two towers

The `mixed` plan adds Valley. Ridge keeps its client IDs and access slot. Each board now divides radio time between access and the same bidirectional link. Reserve that link at both ends. Backhaul neighbor numbers are node IDs.

~~~text
! ridge-mixed.cfg
! One radio time-shares client and feeder turns.
version 1
hostname ridge-mixed
feature loracell
feature directory
!
node-id 101
site-id 1
identity key-ref device
clock source pps
!
interface lora0
  access cell 1 profile sr channel-slot 1
  backhaul neighbor 201 channel-slot 1 pairs 1
  no shutdown
!
router loracell 5/34
  directory primary peer 201 via backhaul
  client-limit 1024
  storage flash
~~~

~~~text
! valley-mixed.cfg
! One radio time-shares client and feeder turns.
version 1
hostname valley-mixed
feature loracell
feature directory
!
node-id 201
site-id 2
identity key-ref device
clock source pps
!
interface lora0
  access cell 2 profile sr channel-slot 2
  backhaul neighbor 101 channel-slot 1 pairs 1
  no shutdown
!
router loracell 5/34
  directory standby peer 101 via backhaul
  client-limit 1024
  storage flash
~~~

Only authorize the transition after the second node has received and verified a complete copy. During the initial copy freeze changes to the register. A role change in a file alone cannot transfer authority.

## Tower Wi-Fi

The `dedicated` plan keeps the same two cells. Move the backhaul command from each access board to a new radio on its site LAN. A board has one physical LoRa interface. A dedicated backhaul board consumes no access slot. The far end now addresses the new board's node ID.

~~~text
! ridge.cfg
! Keep this cell and node ID when moving its link off the access radio.
version 1
hostname ridge
feature loracell
feature tower-wifi
feature directory
!
node-id 101
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode access-point
  profile site-1
  no shutdown
!
interface lora0
  access cell 1 profile sr channel-slot 1
  no shutdown
!
router loracell 5/34
  directory primary peer 201 via backhaul
  client-limit 1024
  storage flash
~~~

~~~text
! ridge-bh1.cfg
! Dedicated link 1. Both radios use the same backhaul position.
version 1
hostname ridge-bh1
feature loracell
feature tower-wifi
!
node-id 102
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-1
  no shutdown
!
interface lora0
  backhaul neighbor 202 channel-slot 1 pairs 1
  no shutdown
!
router loracell 5/34
~~~

<details>
<summary>Valley, the other end of the dedicated link</summary>

~~~text
! valley.cfg
! Keep this cell and node ID when moving its link off the access radio.
version 1
hostname valley
feature loracell
feature tower-wifi
feature directory
!
node-id 201
site-id 2
identity key-ref device
clock source pps
!
interface tower-wifi
  mode access-point
  profile site-2
  no shutdown
!
interface lora0
  access cell 2 profile sr channel-slot 2
  no shutdown
!
router loracell 5/34
  directory standby peer 101 via backhaul
  client-limit 1024
  storage flash
~~~

~~~text
! valley-bh1.cfg
! Dedicated link 1. Both radios use the same backhaul position.
version 1
hostname valley-bh1
feature loracell
feature tower-wifi
!
node-id 202
site-id 2
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-2
  no shutdown
!
interface lora0
  backhaul neighbor 102 channel-slot 1 pairs 1
  no shutdown
!
router loracell 5/34
~~~

</details>

One access point per site uses a local, isolated tower LAN. A matching profile supplies Wi-Fi credentials, authenticated board membership and local IP settings. Station identity is checked independently of the Wi-Fi password. Site 1 and site 2 have different profiles. There is no WAN, time transfer or general packet forwarding through the AP. Each LoRa radio has its own PPS. Site-local traffic uses Wi-Fi when it crosses boards.

### Coverage with few boards

The separate `coverage` profile puts one MR tower between a long-range cell and a four-seat home extender. The first two boards keep the directory copies. The extender has a parent, no transit rights and no independent prefix. The 30-second idle setting controls the additional alarm opportunity. A first message can still use each ten-second beat.

<details>
<summary>MR hub, LR tower and SR home extender</summary>

~~~text
! summit.cfg
! Coverage example. The plan must time-share both feeders on this board.
version 1
hostname summit
feature loracell
feature directory
!
node-id 101
site-id 1
identity key-ref device
clock source pps
!
interface lora0
  access cell 1 profile mr channel-slot 1
  backhaul neighbor 201 channel-slot 1 pairs 1
  backhaul neighbor 301 channel-slot 2 pairs 1
  no shutdown
!
router loracell 5/34
  directory primary peer 201 via backhaul
  client-limit 1024
  storage flash
~~~

~~~text
! pass.cfg
! Long-range access. Holds a cold copy over its existing link.
version 1
hostname pass
feature loracell
feature directory
!
node-id 201
site-id 2
identity key-ref device
clock source pps
!
interface lora0
  access cell 2 profile lr channel-slot 2
  backhaul neighbor 101 channel-slot 1 pairs 1
  no shutdown
!
router loracell 5/34
  directory standby peer 101 via backhaul
  client-limit 1024
  storage flash
~~~

~~~text
! cabin.cfg
! Four local seats. Parent only. No transit or separate prefix.
version 1
hostname cabin
feature loracell
feature extender
!
node-id 301
site-id 3
identity key-ref device
clock source pps
!
interface lora0
  access cell 3 profile sr channel-slot 3
  backhaul neighbor 101 channel-slot 2 pairs 1
  no shutdown
!
router loracell 5/34
  parent 101
  resident-limit 4
  alarm-idle 30
~~~

</details>

## Eight access slots

Within one coordination area, operators select **access positions 1–8** and **backhaul positions 1–4**. Both endpoints select the same backhaul position. Numbering starts at one here and zero in the simulator. A slot selects a position in a hopping schedule. It does not pin a frequency or identify a client. Peering uses backhaul positions. Legacy radios use a separately selected channel.

| Plan | Access at Ridge | Access at Valley | Backhaul slots | Pairs per link per beat | Radios per site |
|---|---|---|---|---:|---:|
| dedicated | 1 | 2 | 1 | 1 | 2 |
| double | 1, 3 | 2, 4 | 1 | 1 | 3 |
| dense | 1, 3, 5, 7 | 2, 4, 6, 8 | 1 | 1 | 5 |
| fast | Same | Same | 1 | 3 | 5 |
| parallel | Same | Same | 1, 2, 3 | 1 | 7 |
| maximum | Same | Same | 1, 2, 3, 4 | 1 | 8 |

Each expansion board below supplies an independent access cell with its own users. Add the following pair for `double`.

~~~text
! ridge-cell2.cfg
! Additional independent cell. No new network prefix.
version 1
hostname ridge-cell2
feature loracell
feature tower-wifi
!
node-id 112
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-1
  no shutdown
!
interface lora0
  access cell 3 profile sr channel-slot 3
  no shutdown
!
router loracell 5/34
~~~

~~~text
! valley-cell2.cfg
! Additional independent cell. No new network prefix.
version 1
hostname valley-cell2
feature loracell
feature tower-wifi
!
node-id 212
site-id 2
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-2
  no shutdown
!
interface lora0
  access cell 4 profile sr channel-slot 4
  no shutdown
!
router loracell 5/34
~~~

<details>
<summary>Add the remaining four access radios for dense</summary>

~~~text
! ridge-cell3.cfg
! Additional independent cell. No new network prefix.
version 1
hostname ridge-cell3
feature loracell
feature tower-wifi
!
node-id 113
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-1
  no shutdown
!
interface lora0
  access cell 5 profile sr channel-slot 5
  no shutdown
!
router loracell 5/34
~~~

~~~text
! valley-cell3.cfg
! Additional independent cell. No new network prefix.
version 1
hostname valley-cell3
feature loracell
feature tower-wifi
!
node-id 213
site-id 2
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-2
  no shutdown
!
interface lora0
  access cell 6 profile sr channel-slot 6
  no shutdown
!
router loracell 5/34
~~~

~~~text
! ridge-cell4.cfg
! Additional independent cell. No new network prefix.
version 1
hostname ridge-cell4
feature loracell
feature tower-wifi
!
node-id 114
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-1
  no shutdown
!
interface lora0
  access cell 7 profile sr channel-slot 7
  no shutdown
!
router loracell 5/34
~~~

~~~text
! valley-cell4.cfg
! Additional independent cell. No new network prefix.
version 1
hostname valley-cell4
feature loracell
feature tower-wifi
!
node-id 214
site-id 2
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-2
  no shutdown
!
interface lora0
  access cell 8 profile sr channel-slot 8
  no shutdown
!
router loracell 5/34
~~~

</details>

To try `fast`, replace both bh1 files in the dense layout with the following. The schedule must have room at both sites. A pair is one turn each way in a ten-second beat.

~~~text
! ridge-fast.cfg
! Alternative to bh1. One link with three two-way exchanges per beat.
version 1
hostname ridge-fast
feature loracell
feature tower-wifi
!
node-id 102
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-1
  no shutdown
!
interface lora0
  backhaul neighbor 202 channel-slot 1 pairs 3
  no shutdown
!
router loracell 5/34
~~~

~~~text
! valley-fast.cfg
! Alternative to bh1. One link with three two-way exchanges per beat.
version 1
hostname valley-fast
feature loracell
feature tower-wifi
!
node-id 202
site-id 2
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-2
  no shutdown
!
interface lora0
  backhaul neighbor 102 channel-slot 1 pairs 3
  no shutdown
!
router loracell 5/34
~~~

<details>
<summary>Instead use parallel radio links when each lane has only one pair available</summary>

Keep bh1 in place. Add bh2 and bh3 at both sites for `parallel`. Add bh4 for `maximum`. The full layout spends the entire conservative 32-position budget. A new peer in this same area would need an available appointment or a revised plan.

~~~text
! ridge-bh2.cfg
! Dedicated link 2. Both radios use the same backhaul position.
version 1
hostname ridge-bh2
feature loracell
feature tower-wifi
!
node-id 103
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-1
  no shutdown
!
interface lora0
  backhaul neighbor 203 channel-slot 2 pairs 1
  no shutdown
!
router loracell 5/34
~~~

~~~text
! valley-bh2.cfg
! Dedicated link 2. Both radios use the same backhaul position.
version 1
hostname valley-bh2
feature loracell
feature tower-wifi
!
node-id 203
site-id 2
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-2
  no shutdown
!
interface lora0
  backhaul neighbor 103 channel-slot 2 pairs 1
  no shutdown
!
router loracell 5/34
~~~

~~~text
! ridge-bh3.cfg
! Dedicated link 3. Both radios use the same backhaul position.
version 1
hostname ridge-bh3
feature loracell
feature tower-wifi
!
node-id 104
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-1
  no shutdown
!
interface lora0
  backhaul neighbor 204 channel-slot 3 pairs 1
  no shutdown
!
router loracell 5/34
~~~

~~~text
! valley-bh3.cfg
! Dedicated link 3. Both radios use the same backhaul position.
version 1
hostname valley-bh3
feature loracell
feature tower-wifi
!
node-id 204
site-id 2
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-2
  no shutdown
!
interface lora0
  backhaul neighbor 104 channel-slot 3 pairs 1
  no shutdown
!
router loracell 5/34
~~~

~~~text
! ridge-bh4.cfg
! Dedicated link 4. Both radios use the same backhaul position.
version 1
hostname ridge-bh4
feature loracell
feature tower-wifi
!
node-id 105
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-1
  no shutdown
!
interface lora0
  backhaul neighbor 205 channel-slot 4 pairs 1
  no shutdown
!
router loracell 5/34
~~~

~~~text
! valley-bh4.cfg
! Dedicated link 4. Both radios use the same backhaul position.
version 1
hostname valley-bh4
feature loracell
feature tower-wifi
!
node-id 205
site-id 2
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-2
  no shutdown
!
interface lora0
  backhaul neighbor 105 channel-slot 4 pairs 1
  no shutdown
!
router loracell 5/34
~~~

</details>

The [channel check](../../tools/loracell_site.py) includes ordinary packets, packets crossing a 400 ms interval and carryover from the previous interval. It enumerates all 32 phases. Physical isolation, regional rules, rolling dwell, spectrum coordination with legacy radios and all mixed-mode schedules still require separate validation.

## Directory and SD

Set `client-limit` per home network. Both directory holders must agree. Through 1,024 registered identities either flash or SD is allowed. At 1,025 and above **both require SD**, even when only a few users are active. A board with a built-in card slot can hold a copy. An access-only node needs no card. Account for retained revocations within the provisioned slots.

### Two boards at one tower

Use the `local-copy` plan when there is only one site. The second board needs only tower Wi-Fi. It protects against a board failure. Loss of the entire site takes both copies offline.

~~~text
! ridge-local.cfg
! Local two-board alternative. Both share the same failure site.
version 1
hostname ridge-local
feature loracell
feature tower-wifi
feature directory
!
node-id 101
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode access-point
  profile site-1
  no shutdown
!
interface lora0
  access cell 1 profile sr channel-slot 1
  no shutdown
!
router loracell 5/34
  directory primary peer 110 via tower-wifi
  client-limit 1024
  storage flash
~~~

~~~text
! ridge-copy.cfg
! Passive copy only. Unlock requires operator recovery authority.
version 1
hostname ridge-copy
feature loracell
feature tower-wifi
feature directory
!
node-id 110
site-id 1
identity key-ref device
!
interface tower-wifi
  mode station
  profile site-1
  no shutdown
!
router loracell 5/34
  directory standby peer 101 via tower-wifi
  client-limit 1024
  storage flash
~~~

### Built-in SD at two towers

Use these two files with the existing bh1 pair for `onboard-sd`. Prepare the cards and verify both copies before raising the limit. For an existing flash pair freeze registration, take a protected export, migrate and verify one holder at a time, then adopt the higher limit together. A missing card cannot initialize an empty network.

<details>
<summary>2,048 registrations with a radio and SD in each directory holder</summary>

~~~text
! ridge-sd.cfg
! Built-in SD. Require verified media before opening directory service.
version 1
hostname ridge-sd
feature loracell
feature tower-wifi
feature directory
!
node-id 101
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode access-point
  profile site-1
  no shutdown
!
interface lora0
  access cell 1 profile sr channel-slot 1
  no shutdown
!
router loracell 5/34
  directory primary peer 201 via backhaul
  client-limit 2048
  storage sd
~~~

~~~text
! valley-sd.cfg
! Built-in SD. Require verified media before opening directory service.
version 1
hostname valley-sd
feature loracell
feature tower-wifi
feature directory
!
node-id 201
site-id 2
identity key-ref device
clock source pps
!
interface tower-wifi
  mode access-point
  profile site-2
  no shutdown
!
interface lora0
  access cell 2 profile sr channel-slot 2
  no shutdown
!
router loracell 5/34
  directory standby peer 101 via backhaul
  client-limit 2048
  storage sd
~~~

</details>

### Controller-only Wi-Fi members

For `controllers`, keep bh1 at each site. Move the registry to two IP-only members with SD. Local radio boards retain deadlines, leases, short aliases and hot routes. The controllers handle persistent ownership. The remote replica still traverses the site's LoRa backhaul. The controller adds no cell and no radio slot.

~~~text
! ridge-ap.cfg
! This tower schedules the cell. Its two directory endpoints are separate nodes.
version 1
hostname ridge-ap
feature loracell
feature tower-wifi
!
node-id 101
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode access-point
  profile site-1
  no shutdown
!
interface lora0
  access cell 1 profile sr channel-slot 1
  no shutdown
!
router loracell 5/34
  directory server 110 backup 210
~~~

~~~text
! ridge-db.cfg
! Wi-Fi member with SD. No radio, serving cell or timing service.
version 1
hostname ridge-db
feature loracell
feature tower-wifi
feature directory
!
node-id 110
site-id 1
identity key-ref device
!
interface tower-wifi
  mode station
  profile site-1
  no shutdown
!
! Future transport placeholders. They cannot carry traffic in this profile.
interface ethernet0
  shutdown
interface cellular0
  shutdown
!
router loracell 5/34
  directory primary peer 210 via backhaul
  client-limit 8192
  storage sd
~~~

<details>
<summary>Valley AP and controller</summary>

~~~text
! valley-ap.cfg
! This tower schedules the cell. Its two directory endpoints are separate nodes.
version 1
hostname valley-ap
feature loracell
feature tower-wifi
!
node-id 201
site-id 2
identity key-ref device
clock source pps
!
interface tower-wifi
  mode access-point
  profile site-2
  no shutdown
!
interface lora0
  access cell 2 profile sr channel-slot 2
  no shutdown
!
router loracell 5/34
  directory server 110 backup 210
~~~

~~~text
! valley-db.cfg
! Wi-Fi member with SD. No radio, serving cell or timing service.
version 1
hostname valley-db
feature loracell
feature tower-wifi
feature directory
!
node-id 210
site-id 2
identity key-ref device
!
interface tower-wifi
  mode station
  profile site-2
  no shutdown
!
router loracell 5/34
  directory standby peer 110 via backhaul
  client-limit 8192
  storage sd
~~~

</details>

The optional Ethernet and cellular interfaces are reserved names with only `shutdown` accepted. A future transport role can coexist on one board. It must have explicit routes, authenticated peers and resource limits before it can forward anything. No tested plan uses outside IP connectivity.

## Gateways

For `gateways`, start from the dedicated layout. Attach either or both fixed-channel radios to Ridge Wi-Fi. One board serves one legacy protocol, channel and preset. Each gateway gets its own contact identity. This is an opt-in application gateway. It can read the text. Use the separate [opaque tunnel design](../loracell-compat.md) for unchanged legacy traffic. Never run the same route through both.

~~~text
! ridge-mc.cfg
! One fixed legacy profile. Only this pinned pair and inbound group are enabled.
version 1
hostname ridge-mc
feature loracell
feature tower-wifi
feature gateway
!
node-id 130
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-1
  no shutdown
!
interface lora0
  legacy meshcore preset us channel mc-local
  no shutdown
!
router loracell 5/34
  gateway ridge-mc epoch 1
  contact 17 key-ref mc-contact permit 1207 generation 7
  group import mc-local to 40
~~~

~~~text
! ridge-mt.cfg
! One fixed legacy profile. Only this pinned pair and inbound group are enabled.
version 1
hostname ridge-mt
feature loracell
feature tower-wifi
feature gateway
!
node-id 131
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-1
  no shutdown
!
interface lora0
  legacy meshtastic preset mediumfast channel mt-local
  no shutdown
!
router loracell 5/34
  gateway ridge-mt epoch 1
  contact 42 key-ref mt-contact permit 1208 generation 7
  group import mt-local to 41
~~~

Each `contact` permits exactly one pinned legacy contact and one native client generation. Use a new service epoch when the key, mapping or enrollment changes. The channel import is one-way. Legacy posts carry unverified attribution. No group export, receipt per listener, cross-protocol relay or implied DM permission is enabled. A gateway's own ACK cannot produce a native endpoint receipt.

A high-volume collector can join tower Wi-Fi to receive an authorized local stream. Ordinary short-range field collectors remain subscribed LoRa clients. They use access capacity, need no tower config and gain no routing permission.

~~~text
! collector.cfg
! Busy site-local collector. Ordinary field receivers stay on LoRa access.
version 1
hostname collector
feature loracell
feature tower-wifi
feature collector
!
node-id 140
site-id 1
identity key-ref device
!
interface tower-wifi
  mode station
  profile site-1
  no shutdown
!
router loracell 5/34
  subscribe sensor 9
~~~

## Peering

The `peered` layout links sister networks 5/34 and 5/17 across two paths. Only border routers have the external policy. The preferred border initiates on position 3. The alternate link uses position 4. Sites within 5/34 already use backhaul position 1 and those within 5/17 use position 2. Ordinary nodes use their network's configured exit. No new client routes are distributed.

~~~text
! ridge-border.cfg
! Authenticated direct neighbors only. Lower preference wins. No implicit transit.
version 1
hostname ridge-border
feature loracell
feature tower-wifi
feature peering
!
node-id 150
site-id 1
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-1
  no shutdown
!
interface lora0
  peering channel-slot 3 pairs 1
  no shutdown
!
router loracell 5/34
  peer-mode auto
  trust-profile county
  policy-version 12
  peer-limit 8
  preference 100
  permit roaming
  permit dm-home receipt
  block network 5/99
~~~

~~~text
! north-border.cfg
! Authenticated direct neighbors only. Lower preference wins. No implicit transit.
version 1
hostname north-border
feature loracell
feature tower-wifi
feature peering
!
node-id 350
site-id 3
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-3
  no shutdown
!
interface lora0
  peering channel-slot 3 pairs 1
  no shutdown
!
router loracell 5/17
  peer-mode open
  trust-profile county
  policy-version 12
  peer-limit 8
  preference 100
  permit roaming
  permit dm-home receipt
  block network 5/99
~~~

<details>
<summary>Second independent path and the sister network's local towers</summary>

~~~text
! valley-border.cfg
! Authenticated direct neighbors only. Lower preference wins. No implicit transit.
version 1
hostname valley-border
feature loracell
feature tower-wifi
feature peering
!
node-id 250
site-id 2
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-2
  no shutdown
!
interface lora0
  peering channel-slot 4 pairs 1
  no shutdown
!
router loracell 5/34
  peer-mode auto
  trust-profile county
  policy-version 12
  peer-limit 8
  preference 110
  permit roaming
  permit dm-home receipt
  block network 5/99
~~~

~~~text
! south-border.cfg
! Authenticated direct neighbors only. Lower preference wins. No implicit transit.
version 1
hostname south-border
feature loracell
feature tower-wifi
feature peering
!
node-id 450
site-id 4
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-4
  no shutdown
!
interface lora0
  peering channel-slot 4 pairs 1
  no shutdown
!
router loracell 5/17
  peer-mode open
  trust-profile county
  policy-version 12
  peer-limit 8
  preference 110
  permit roaming
  permit dm-home receipt
  block network 5/99
~~~

~~~text
! north.cfg
! Sister network. Cell numbers have local scope.
version 1
hostname north
feature loracell
feature tower-wifi
feature directory
!
node-id 301
site-id 3
identity key-ref device
clock source pps
!
interface tower-wifi
  mode access-point
  profile site-3
  no shutdown
!
interface lora0
  access cell 1 profile sr channel-slot 3
  no shutdown
!
router loracell 5/17
  directory primary peer 401 via backhaul
  client-limit 1024
  storage flash
~~~

~~~text
! north-bh1.cfg
! Internal link for the sister network.
version 1
hostname north-bh1
feature loracell
feature tower-wifi
!
node-id 302
site-id 3
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-3
  no shutdown
!
interface lora0
  backhaul neighbor 402 channel-slot 2 pairs 1
  no shutdown
!
router loracell 5/17
~~~

~~~text
! south.cfg
! Sister network. Cell numbers have local scope.
version 1
hostname south
feature loracell
feature tower-wifi
feature directory
!
node-id 401
site-id 4
identity key-ref device
clock source pps
!
interface tower-wifi
  mode access-point
  profile site-4
  no shutdown
!
interface lora0
  access cell 2 profile sr channel-slot 4
  no shutdown
!
router loracell 5/17
  directory standby peer 301 via backhaul
  client-limit 1024
  storage flash
~~~

~~~text
! south-bh1.cfg
! Internal link for the sister network.
version 1
hostname south-bh1
feature loracell
feature tower-wifi
!
node-id 402
site-id 4
identity key-ref device
clock source pps
!
interface tower-wifi
  mode station
  profile site-4
  no shutdown
!
interface lora0
  backhaul neighbor 302 channel-slot 2 pairs 1
  no shutdown
!
router loracell 5/17
~~~

</details>

- Omit the peering feature to stay private. A configured border can also use `peer-mode closed`. `auto` initiates a direct session. `open` listens and accepts eligible initiators. Two passive borders wait. Two initiators use one session with a deterministic initiator selected by network ID.
- Automatic admission requires a provisioned contact opportunity, fresh authenticated node identity and network delegation under the agreed trust profile. An unknown or blocked prefix, stale policy or full table prevents peering. There is no unauthenticated public enrollment.
- The intersection of both policies applies. `permit roaming` allows a visitor to request admission. `permit dm-home receipt` covers that visitor and home correspondents including receipts. Local capacity and home authorization still apply. Peering never implies a second link, onward transit or access to arbitrary remote residents.
- Default group export limit is zero. Sensor export, priority elevation, transit and imported groups remain disabled in this subset. No arbitrary legacy service crosses the peer link. The two borders of one operator need the same current signed policy. Each operator owns its version independently.
- Lower preference wins among ready routes. A detected loss selects only an already authorized replacement. One successful peer creates network reachability at its own exit. It cannot grant trust to another border. Replace stale policy before accepting new visits.

## Dial plan

Default `dial-plan home` interprets omitted fields against the sender's authenticated home network even while visiting. A gateway has its own fixed home context. A shorter number does not grant delivery permission. Save the fully expanded address.

| Typed by a client from 5/34 | Permanent destination | Initial address bytes | Private gateway example |
|---|---|---:|---|
| `1207` | `5/34/1207` | 2 | `@1207!42 test` |
| `17/1207` | `5/17/1207` | 3 | `@17/1207 test` |
| `8/17/1207` | `8/17/1207` | 4 | `@8/17/1207 test` |

Only the first example is authorized for the sample MeshCore contact. The others illustrate syntax. Ticket 42 requests an endpoint notice. The gateway pilot accepts 16 UTF-8 bytes of message text. The address contains eight region bits, nine network bits and fifteen home client bits. Client zero is reserved. Cell and node numbers are separate.

## Operational defaults

| Setting | Initial behavior |
|---|---|
| Enrollment | `invite` by default. `closed` stops new claims. `open` allows a free-ID claim subject to fresh proof, ownership checks and capacity. |
| [Bluetooth client hotspots](hotspot.md) | Off. Set `hotspot-limit 1` through `hotspot-limit 8` on the directory owner and its standby to cap guests per authorized radio. Each guest still needs its own admission. |
| Renewal | 30 days with starts spread over days 24–27. A reboot or change of context still requires fresh admission. |
| Directory | One explicitly configured writer. A paired network waits for durable replication before issuing a permanent new grant. No election on timeout. |
| Radio | Ten-second beats, 60-second full schedules and 30 ms guards. Access profiles use modeled SR, MR or LR seats. |
| LAN | Local AP and stations only. No default Internet route, BLE transport or time relay. |
| Backhaul | 192-record link queues, native traffic first, no discovery flood. A dedicated lane requires matching slots and pair counts. |
| Isolation | No cross-network services, legacy bridging or unlisted gateway contacts until explicitly allowed. |

These are proposed startup semantics. The checker validates the listed subset. On-device key storage, certificate provisioning, schedule installation, signed configuration commits and runtime commands are outside the reader.

## Check the files

Run at the repository root with Python 3.11. The first command verifies this guide. The second also extracts ordinary text files and one list of participating files per example. Use a new output directory.

~~~sh
mkdir -p artifacts/local
python3.11 -B tools/loracell_border_plan.py
python3.11 -B tools/loracell_border_plan.py --extract artifacts/local/operator-review
~~~

The 14 lists each name the files to load together. Three more directories, `star24`, `line24` and `ring24`, contain 28 generated boards per regional inventory and the site-to-site link list. These examples use the simulator's shared `range4` schedule for one operator at 5/34. A schedule reference selects a preset and board position. It requires an installed matching calendar. It cannot be mixed with manual slot assignments.

Read the [simulation and recovery report](findings.md) for results and limitations. The optional `--book` argument reads an edited Markdown copy. The checks expect the reference plan names, dial examples and test contact bindings. The future shell could expose the same tree through `show running-config`, `show directory`, `show tower-wifi` and `show peering`. Those commands are not implemented.

To generate the offline images and check round trips with an ephemeral signing key, run `python3.11 -B tools/loracell_config_binary.py artifacts/local/operator-images` with Node.js available and a fresh output directory. The images do not install the [five-second calendar](../five-second/README.md).

<details>
<summary>Exact file membership of each checked example</summary>

~~~plans
solo solo
mixed ridge-mixed valley-mixed
dedicated ridge valley ridge-bh1 valley-bh1
double ridge valley ridge-bh1 valley-bh1 ridge-cell2 valley-cell2
dense ridge valley ridge-bh1 valley-bh1 ridge-cell2 valley-cell2 ridge-cell3 valley-cell3 ridge-cell4 valley-cell4
fast ridge valley ridge-cell2 valley-cell2 ridge-cell3 valley-cell3 ridge-cell4 valley-cell4 ridge-fast valley-fast
parallel ridge valley ridge-bh1 valley-bh1 ridge-cell2 valley-cell2 ridge-cell3 valley-cell3 ridge-cell4 valley-cell4 ridge-bh2 valley-bh2 ridge-bh3 valley-bh3
maximum ridge valley ridge-bh1 valley-bh1 ridge-cell2 valley-cell2 ridge-cell3 valley-cell3 ridge-cell4 valley-cell4 ridge-bh2 valley-bh2 ridge-bh3 valley-bh3 ridge-bh4 valley-bh4
local-copy ridge-local ridge-copy
onboard-sd ridge-sd valley-sd ridge-bh1 valley-bh1
controllers ridge-ap valley-ap ridge-bh1 valley-bh1 ridge-db valley-db
coverage summit pass cabin
gateways ridge valley ridge-bh1 valley-bh1 ridge-mc ridge-mt collector
peered ridge valley ridge-bh1 valley-bh1 north south north-bh1 south-bh1 ridge-border valley-border north-border south-border
~~~

</details>

© 2026 Jonathan Yantis. Original documentation and examples licensed under MIT.
