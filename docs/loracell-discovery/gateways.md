# Adding radios and finding gateways

[Small installation](findings.md) · [Medium networks](medium.md) · [Dedicated gateway capacity](capacity.md) · [Simulator](../../tools/loracell_members.py)

**The installer selects a role at a trusted site.** For another LoRaCell radio, choose Access or Backhaul. For a legacy radio, choose MeshCore or Meshtastic. The issuer verifies authorization and a unique device identity. The local AP supplies the site and tower network. Each LoRa radio still needs PPS. The model assumes approval is already present.

## Additional radios at one tower

| Role | What changes | What stays fixed |
|---|---|---|
| Backhaul | Existing mixed links move to one dedicated board. Update the neighbor ID at each far end. | The serving access radio, cell, client IDs, link positions and pair counts. |
| Access | A new independent SR cell at the same site uses an available position. | Existing assignments and directory roles. No forced client transfers. |
| Legacy gateway | A Wi-Fi member runs one fixed legacy protocol and channel. | No new native access cell, directory rights or new legacy DM contacts. |

The example moves Ridge's three links off board 101 onto board 102 and adds board 103 as a second cell. Site 1 retains its original cell. The planner emits a complete paired configuration for each step. Loss of control during a move needs the same staging, fallback and reconciliation as other endpoint changes. A dedicated radio frees access time. More capacity on a link also requires available turns on the other end.

The small example reserves two optional access positions within its proposed 31-center profile. The existing 24 occupied or reserved positions stay fixed. Two more access cells require three positions each including carryover. Allowing a station on Wi-Fi by itself cannot create another RF position.

In [256 town layouts per size](expansion.csv), the 24-site, ten-second planner placed 252 complete networks. Without moving any other assignments, 243 of those 252 had space for another root access cell, 178 for two. At 12 sites, 244/256 had space for one. This is a geometry test. It excludes interference between co-located transmitters and receivers, antenna isolation, CPU load and directory changes. It does not test load sharing under a single cell ID.

## Automatic gateway membership

The local operator enables one approved service profile per protocol. The simulator imports the legacy preset and channel reference from the [revision 1 examples](../loracell-core/configuration.md#gateways). An installer does not type a remote gateway ID. The current experiment models the membership decision at the local issuer. It assumes authenticated, current registrations and reachability. The membership messages, RF survey, expiry clock and gateway firmware remain to be implemented.

1. The first gateway registers locally and monitors its legacy channel. No remote egress exists.
2. A second compatible gateway joins automatically on a different authorized RF segment. The network installs one forwarding tree for the selected group, over the existing LoRa backhaul. The third member adds a branch. Every pair does not need its own tunnel.
3. A different network, stale epoch, untrusted board, unmatched channel profile or different protocol does not join this service. A MeshCore gateway cannot transparently carry MeshCore frames out a Meshtastic radio. Cross-protocol application translation requires separate permission.
4. A known overlapping segment gets one transmitter. Positive observations of the same original legacy frame merge affected coverage areas. An unknown footprint stays in monitor mode. Silence alone cannot prove RF isolation. The example supplies separate surveyed areas as an assumption. A standby requires confirmed retirement or expiry of its predecessor before takeover.
5. Keep the group direction and legacy domain scoped. Suppress duplicate or reflected frames, retain a bounded history and expire stale work. Never use the native application gateway and opaque tunnel to export the same route. Losing a peer removes its branch when the issuer marks it unavailable. A single remaining gateway returns to monitoring.

New gateway membership uses an experimental JSON service record alongside the native tower twin. It never copies a gateway's contact directory to a new board. The approved startup grammar is unchanged. The installer still needs an authorized channel profile and the corresponding legacy provisioning for each radio.

## Listener checks

These [group trials](groups.csv) assume the gateways are already admitted. Each uses one backhaul pair per link per ten seconds and one best-effort copy per directed branch. There are no automatic DM exports, group receipts or tunnel retries. Each run has 24 Ridge users and eight per building. Sixteen seeds per case each score two hours with local DMs and background traffic. The first two gateways connect Ridge and Office. The third adds Hall. Counts represent listener-post opportunities.

| Selected legacy profile | Gateways | Heard ≤10 s | Heard ≤60 s | Total additional backhaul RF s/h |
|---|---:|---:|---:|---:|
| MeshCore US | 2 | 2,295/3,072 | 2,526/3,072 (82.23%) | 4.22 |
| MeshCore US | 3 | 4,829/7,168 | 5,748/7,168 (80.19%) | 10.31 |
| Meshtastic MediumFast | 2 | 2,307/3,072 | 2,535/3,072 (82.52%) | 4.01 |
| Meshtastic MediumFast | 3 | 4,861/7,168 | 5,774/7,168 (80.55%) | 9.86 |

The modeled segments are isolated and use idealized event identities. Shared RF coverage is checked separately as a membership rule. Real legacy duplicate recognition, path changes and the security of channel bindings need independent verification. Automatic membership does not guarantee message delivery.

## Reproduce

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/members.XXXXXXXX)
python3.11 -B tools/loracell_members.py "$out/results"
python3.11 -B tools/test_loracell_members.py
~~~

The output folders `access` and `backhaul` contain complete startup files. The two protocol folders show the native base twin and the separate membership observations. These examples are alternatives. They use no private keys, live device identities or Internet uplink.

© 2026 Jonathan Yantis. Text and code MIT. Original simulation tables CC BY 4.0.
