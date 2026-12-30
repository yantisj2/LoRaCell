# Chat between MeshCore, Meshtastic and LoRaCell

**Use one real gateway contact on each participating legacy network. Give an opted-in LoRaCell user a stable extension behind it.** A legacy user sends an ordinary direct message to the gateway and includes the extension at the start of the text. The gateway can also connect two existing networks without admitting any LoRaCell users.

This is a proposed application service with a working offline model. There is no firmware adapter, radio or key material in this experiment. The [earlier migration tunnel](loracell-migration.md) continues to carry opaque frames between segments of the same protocol. Keep that option for traffic that can stay private between the original endpoints.

[Gateway rules](../tools/loracell_gateway.py) · [Native leg simulation](../tools/loracell_gateway_sim.py) · [Two-radio simulation](../tools/loracell_gateway_pair.py) · [Tests](../tools/test_loracell_gateway.py)

## What a user sees

An operator advertises a contact called Ridge with a fixed default region 5 and network 34. A legacy user saves and verifies that contact once. The following examples fit the pilot's short text budget.

| Text sent privately to Ridge | Where it goes |
|---|---|
| `@1207 Trail open?` | LoRaCell user `5/34/1207` |
| `@17/1207 Trail open?` | User `5/17/1207` in another network |
| `@8/17/1207 Trail open?` | User `8/17/1207` in another region |
| `@1207!42 Gate closed` | Same local user, with a request for a return notice labeled 42 |
| `@mt42 Meet at noon` | Meshtastic contact 42, if the operator paired this MeshCore gateway with a Meshtastic gateway and allowed that contact pair |
| `@mc17 On my way` | MeshCore contact 17 on the return path |

The first three forms reuse the [8/9/15 home address](loracell-interregion.md). Applying the shortest unambiguous form requires no alias allocator. The service has a fixed registry, region and network. When a user roams, their extension stays put. A different gateway with another default context can always use the long form within the same registry. Keep defaults fixed for the life of the contact. Changing them under the same name could misdirect a saved short address.

A LoRaCell recipient sees a reply destination such as `mc/ridge/17`. The service directory binds 17 to an approved legacy contact. On the return trip Ridge sends `@1207 On my way` to that legacy contact. Reply using the visible extension every time. There is no implicit “last person” because simultaneous conversations share one legacy inbox. The directory numbers for legacy users are assigned, scoped and pinned. Only the LoRaCell extensions are calculated.

**What this buys.** Existing chat apps can display the text using the gateway's contact. Separate conversation threads, presence and contact cards for every LoRaCell user would require app support or separate identities. An optional app could hide the prefix and sort by verified gateway plus extension. A plain-text label by itself is never proof of identity.

## Where trust changes

- A bridge is a participant on each side. The receiving adapter decrypts the authorized message, checks the route and originates a new message under its own identity. The gateway can read the text. Each leg has its own protection. Tell users this before they opt in. Never passively convert DMs sent to another legacy contact.
- MeshCore advertises a public key and uses short hints for packet routing. A short routing hash does not supply a private identity. Its [packet format](https://github.com/meshcore-dev/MeshCore/blob/main/docs/payloads.md) and [direct-message implementation](https://github.com/meshcore-dev/MeshCore/blob/main/src/helpers/BaseChatMesh.cpp#L423-L457) tie private messaging to a real contact. Resolve the full verified contact or fail closed when a companion presents an ambiguous prefix.
- Meshtastic has a 32-bit node number with its own selection, reserved-number and collision handling. Its direct messaging also depends on public keys. See [NodeDB](https://github.com/meshtastic/firmware/blob/develop/src/mesh/NodeDB.cpp#L2297-L2355) and [Meshtastic encryption](https://meshtastic.org/docs/overview/encryption/). Copying the 32-bit LoRaCell ID into a node number would neither reserve it nor supply the required identity. Never turn a public client number into a private key.
- Pin the gateway, contact key, served registry and current LoRaCell enrollment generation. Allow each DM relationship explicitly. A new key, recycled home number or changed policy requires a new approval and service epoch. Discard outstanding work on that boundary. The model receives trusted adapter events. It does not verify wire signatures, persist the directory or implement admission.
- One physical legacy radio stays on one selected preset. A cross-protocol pair uses two different radios on separate carriers at one site, connected by local Wi-Fi. The example assumes sufficient isolation. Native service requires the existing LoRaCell radio and router. No Internet, BLE, carrier switching or shared tower clock is involved.

## Groups are a separate permission

Start with group export, group import, legacy-to-legacy mapping and DM permissions all off. Select one channel on each participating side. A legacy-only group can operate with no matching LoRaCell group. An operator can additionally map an approved LoRaCell group, enable either direction and restrict outbound attribution to consenting members. Use a dedicated shared group whose members understand its audience. Do not export a private room merely because one member has a DM route.

A native post appears as `[LC @1207] Trail open`. Messages arriving from a legacy channel carry an unverified channel attribution. A group post beginning with `@1207` stays a group post. Display names, channel membership and text commands grant no DM authority. [MeshCore's group format](https://github.com/meshcore-dev/MeshCore/blob/main/src/helpers/BaseChatMesh.cpp#L483-L503) includes the display name in the text. [Meshtastic channels](https://meshtastic.org/docs/overview/encryption/#channel-messages) use shared channel credentials.

Assign one active gateway owner per route. An original can go once to each explicitly selected destination. Never re-export an imported post, echo a gateway's own transmission, or move the same service over an overlapping tunnel. Preserve provenance in adapter metadata. The model also rejects reserved bridge prefixes as a secondary precaution. Third-party relays can strip text markers. If origin and ownership cannot be enforced, disable the second route. No group receipts or gateway retries are generated.

## What the checkmark means

A legacy app can show its normal checkmark when the gateway accepts a DM. That can happen before the gateway checks the directory, reaches the other network or sees a receipt. In the busy MeshCore run, 1,914 of 1,920 first-leg acknowledgements returned in 60 seconds. All 1,914 arrived before the native recipient had the text. Only 1,864 of the 1,920 DMs reached that recipient in the same minute.

A sender who needs a report can append `!42` to the destination. Pick a free two-digit ticket. A gateway sends `LC 42 @1207 received` only after observing the matching native endpoint receipt. In the other direction it reports `Legacy ACK` only after the legacy adapter observes the expected acknowledgment. A legacy ACK can carry weaker assurance depending on the firmware and channel. Treat it as a gateway report, never as a native end-to-end receipt or a read receipt. A missing report leaves delivery unknown. The user ticket is just a label. The gateway matches the internal service, epoch, serial and expected endpoint, consumes the correlation once and expires it in 180 seconds.

## What the simulation found

Eight seeds give 16 scored hours per configuration. In the busy case 240 DMs and 60 group posts cross per hour, split evenly by direction. Each participating legacy area also offers 144 local DMs, 24 local posts and 72 background frames/h. About one in four cross-network DMs requests a report. Each row covers 1,920 DMs. Group reach counts intended listener-post pairs, never whole groups.

| Direction | Arrived in 10 s | Arrived in 60 s | Requested report back in 180 s | Group reach in 60 s |
|---|---:|---:|---:|---:|
| MeshCore → LoRaCell | 61.9% | 97.1% | 431/466 (92.5%) | 90.4% |
| LoRaCell → MeshCore | 30.7% | 90.7% | 402/466 (86.3%) | 85.2% |
| Meshtastic → LoRaCell | 59.5% | 97.1% | 422/466 (90.6%) | 90.0% |
| LoRaCell → Meshtastic | 30.9% | 89.9% | 407/466 (87.3%) | 85.3% |
| MeshCore → Meshtastic | 94.3% | 94.3% | 413/502 (82.3%) | 88.6% |
| Meshtastic → MeshCore | 94.2% | 94.4% | 382/465 (82.2%) | 87.5% |

The last two rows share one pair of radios. Those DMs use two short legacy hops and the site LAN. The first four rows include the regional LoRaCell path. These are separate experiments. A user-originated legacy message can be attempted again by the client. The gateway sends only once to the legacy recipient. That asymmetry and the different native access waits are intentional. None of these results establishes 99% interop confirmation.

### What an address costs

These are **gateway radio transmit seconds per hour** in the busy scenario. The totals include ACKs and group forwarding. The one-contact schemes send one modeled advertisement per hour. The hypothetical individual contacts send one each per hour unless preloaded. The protocol does not mandate that interval. Sixteen users are active in all of the address comparisons.

| Legacy presentation | MeshCore US | Meshtastic MediumFast |
|---|---:|---:|
| Groups only, no cross-network DMs | 6.5 | 5.4 |
| One contact, short extensions, no return notices | 35.4 | 47.2 |
| One contact, short extensions, 25% request notices | 40.2 | 52.6 |
| One contact, full numeric names, 25% | 40.2 | 54.5 |
| One contact, every DM requests a notice | 54.5 | 68.4 |
| Preloaded individual contacts, zero announcements, 25% | 39.8 | 49.9 |
| 16 advertised individual contacts, 25% | 46.0 | 54.5 |
| 128 advertised individual contacts, 25% | 89.8 | 86.3 |
| 512 advertised individual contacts, 25% | 239.3 | 194.9 |

The benefit comes mainly from avoiding a large advertised directory. MeshCore block padding often absorbs the short prefix. One 16-byte text and the same text prefixed with `@1207!42 ` both use 38 estimated bytes on a direct hop. See [message construction](https://github.com/meshcore-dev/MeshCore/blob/main/src/helpers/BaseChatMesh.cpp#L423-L441) and [framing](https://github.com/meshcore-dev/MeshCore/blob/main/src/Utils.cpp#L85-L132). At small scale, preloaded individual contacts could be worth exploring for operators who need separate threads. That row grants them perfect prior discovery and omits their key storage, provisioning and firmware cost. It does not establish that stock radios can host multiple identities.

### The first burst limit

The event scenario offers 720 interop DMs and 180 group posts/h. Half the offers are concentrated in ten minutes, with the rest uniformly distributed. At 25% notice requests, 256 history entries retained for five minutes rejected 350 MeshCore-side and 356 Meshtastic-side bridge events across 16 scored hours each. With 384 entries there were zero admission drops and the largest history reached 294 and 293 entries respectively. The peak was 13 pending notices on each gateway with 25% requests, rising to 38 in the every-message case. Keep 64 outstanding notice slots for this trial.

The additional 128 history rows would cost 2 KiB at an illustrative 16 bytes per row. A packed 384-row history and 64 pending records at 32 bytes each would total 8 KiB before keys, buffers, directory and allocator costs. Put that state on the gateway board. The [core controller budget](loracell-r2.md) has little spare internal margin. No target memory was measured here.

## Limits and reproduction

- The native experiment regenerated eight 24-site `home4/plus/hybrid` outage traces using the host-compiled R2 controller and checked their outcome digests against the [saved runs](loracell-outage-seeds.csv). It sampled 8,684 gateway-to-user and 8,698 user-to-gateway inter-cell DM timing pairs, 69 group transmissions from hubs and 489 group arrivals targeted to hubs. Native timing includes a scheduled link outage. Sampling with replacement loses burst and outage alignment. Extra gateway load does **not** feed back into the native scheduler. These rows estimate gateway costs and conditional delivery, with no new claim about native capacity.
- For inbound DMs, start at successful native upload at a hub and time delivery plus receipt arrival back at that hub. For outbound DMs, time the native sender through arrival at a hub, then approximate the notice path with the recorded return transit and downlink after ACK upload. Missing return samples get no credit. Group timing uses actual listener reception or hub queue arrival. Ingress group timing in particular has few independent native samples.
- The separate two-radio experiment runs both carriers on one event clock. It has no LoRaCell RF leg. The two gateway services use distinct fixed identities and one direct Wi-Fi transfer per forwarded record or report. Both studies assume 3 ms local Wi-Fi and 0.1% independent transfer loss.
- Each legacy cell has 24 mutually audible clients with the [existing local RF model](../tools/loracell_compat.py), half-duplex operation, busy-channel waits and 4% or 12% receive loss. Presets are MeshCore US SF7/62.5 kHz and Meshtastic MediumFast SF9/250 kHz. Client DMs use up to three or five source attempts respectively. Direct reception can return a fresh local ACK. Gateway-originated data and status get one attempt. Six legacy users subscribe per area. The simulator assumes known contacts and routes, no discovery flood, no independent background interference, no overlapping repeaters and a reliable way to normalize retry identities.
- The modeled application body is 16 UTF-8 bytes. Gateway addresses and status correlation on the native side assume a pre-established service context. Legacy prefixes are charged on air. The model rejects longer text and never silently truncates it. Local advertisements are assumed to be 116 MeshCore or 96 Meshtastic bytes. Gateway TX sums use four hours per run, including warm-up and drain. Arrival rates use only offers in the middle two hours. The ordinary legacy messages stay in the model when bridging is off.
- There are 528 native/legacy trials in [per-seed data](loracell-gateway-seeds.csv) and [66 summaries](loracell-gateway.csv). The [paired records](loracell-gateway-pair-seeds.csv) contain both directions of 96 two-radio trials, giving [24 directional summaries](loracell-gateway-pair.csv). Reused seeds and populations are paired comparisons.

From the LoRaCell root, use Python 3.11 and a C11 compiler.

```sh
python3.11 -B -m unittest discover -s tools -p 'test_loracell_gateway.py'
out=$(mktemp -d)
python3.11 -B tools/loracell_gateway_sim.py --workers 4 \
  --per-seed "$out/native-seeds.csv" > "$out/native.csv"
python3.11 -B tools/loracell_gateway_pair.py \
  --per-seed "$out/pair-seeds.csv" > "$out/pair.csv"
cmp "$out/native.csv" docs/loracell-gateway.csv
cmp "$out/native-seeds.csv" docs/loracell-gateway-seeds.csv
cmp "$out/pair.csv" docs/loracell-gateway-pair.csv
cmp "$out/pair-seeds.csv" docs/loracell-gateway-pair-seeds.csv
```

Original simulation datasets © 2026 Jonathan Yantis, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Code and documentation use the repository MIT license.
