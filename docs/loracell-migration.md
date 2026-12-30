# Can an existing mesh use LoRaCell for its busiest links?

**Start with one route or one subscribed group.** In the busy four-area simulation, moving just the busiest MeshCore DM route to two gateways raised confirmation on that route from 58.0% to 91.1% in a minute. Adding a dedicated radio at each end immediately gave 90.5%. The first improvement came from changing the path. The extra radios bought earlier receipts across the network, with little change in the one-minute total.

For sustained traffic between all four areas, the strongest candidate for protecting native service is a **dedicated ring with 128-byte turns**. It moves the long path to LoRaCell. Existing users still send and receive on their original local channel. Each end speaks the same legacy protocol. This is a simulator implementation and a proposed gateway contract. Actual client and gateway interoperability remains open.

[Architecture paper, draft 1](../papers/loracell-1g-scaling.pdf) · [Interactive comparison](../sites/loracell/public/index.html#migration) · [258 comparisons](loracell-migration.csv) · [1,672 trials](loracell-migration-seeds.csv) · [Simulator](../tools/loracell_migration.py) · [Tests](../tools/test_loracell_migration.py) · [Earlier one-attempt study](loracell-compat.md)

## What an operator would change

The starting region already has 28 LoRaCell radios across 24 sites. Four additional legacy access radios serve 24, 8, 8 and 24 users. Four intermediate repeaters connect adjacent areas in a ring. That makes 36 infrastructure radios before migration. The figures below assume the existing backbone. A new network would have to build it.

| Operator decision | Simulation plan | Gateway sites | Extra backhaul radios | Old intermediate repeaters retained | Total radios |
|---|---|---:|---:|---:|---:|
| Keep separate networks | `parallel` | 0 | 0 | 4 | 36 |
| Move one subscribed group | `groups` | 4 | 0 | 4 | 36 |
| Move DMs between areas 0 and 3 | `shortcut` | 2 | 0 | 4 | 36 |
| Add a radio at each end of that route | `shortcut2` | 2 | 2 | 4 | 38 |
| Also move the selected group | `corridor2` | 4 | 2 | 4 | 38 |
| Move all inter-area DMs and the group into spare space | `shared` | 4 | 0 | 0 | 32 |
| Also reinforce one link | `pair` or `quickpair` | 4 | 2 | 0 | 34 |
| Reinforce all four links and keep using spare space | `ring` or `quickring` | 4 | 4 | 0 | 36 |
| Separate gateway backhaul from native LoRa frames | `dedicated` or `isolated` | 4 | 4 | 0 | 36 |

The `quick` variants and `isolated` shorten only the extra radios' turns. The staged plan `corridor` combines the busy route and group without extra radios. An existing legacy radio at an upgraded site serves as the gateway in the inventory. Whether it can run a suitable adapter is a separate engineering question. Tower boards communicate over close-range Wi-Fi. **All links between sites use LoRa.** Every tower has its own PPS reference.

## Receipts and group delivery under load

The standard Wi-Fi trials offer 1,536 legacy DMs and 256 group posts per hour alongside 8,422 planned native DMs/h, sensors, alarms and group traffic. Four matched seeds give 8 scored hours and **6,130 inter-area DMs**, or 766.25/h. Each retry belongs to its original DM. The last column measures remote listener-post pairs that succeeded within one minute. There are no group receipts.

| Legacy preset and plan | Confirmed DMs/h by 60 s | First timer | Proof by 10 s | Proof by 60 s | Remote group reach |
|---|---:|---:|---:|---:|---:|
| MeshCore US, original repeaters | 439.0 | 26.6% | 38.0% | 57.3% | 40.1% |
| One selected group | 463.0 | 29.1% | 41.4% | 60.4% | 69.0% |
| One DM route | 582.0 | 29.9% | 51.9% | 76.0% | 45.3% |
| All areas, shared | 742.5 | 33.5% | 76.4% | 96.9% | 83.3% |
| All areas, shared plus 216-byte ring | 746.4 | 58.2% | 88.0% | 97.4% | 83.2% |
| All areas, separate 216-byte ring | 743.6 | 53.8% | 86.2% | 97.0% | 82.5% |
| All areas, separate 128-byte ring | 745.3 | 69.9% | 90.1% | 97.3% | 82.9% |
| Meshtastic MediumFast, original repeaters | 509.5 | 27.7% | 46.5% | 66.5% | 44.3% |
| One selected group | 521.5 | 30.3% | 49.3% | 68.1% | 69.5% |
| One DM route | 571.5 | 34.6% | 54.9% | 74.6% | 47.2% |
| All areas, shared | 644.4 | 41.9% | 67.7% | 84.1% | 80.8% |
| All areas, separate 216-byte ring | 654.6 | 63.4% | 79.7% | 85.4% | 83.9% |
| All areas, separate 128-byte ring | 656.0 | 72.5% | 82.9% | 85.6% | 84.0% |

**A missing receipt has two possible causes.** In the short dedicated ring, 39 MeshCore DMs missed the destination and 129 arrived without proof returning. For MediumFast those counts were 19 and 863. The simulator counted 6,091 and 6,111 arrivals, yet only 5,962 and 5,248 confirmations. Across the four runs, one-minute confirmation ranged from 96.55% to 97.71% for MeshCore and 84.46% to 86.44% for MediumFast. Neither supports a 99% legacy receipt claim.

The cut matters. A 15-minute interruption takes down the 0–3 LoRaCell link. Gateways choose a preinstalled detour after 60 s and return 120 s after restoration. For DMs on the affected pair created during the 15-minute cut, 90.7% and 78.4% were confirmed in a minute on the short dedicated ring. The old repeaters keep their own working link in the parallel control.

### When to leave the old path in place

- **Small segments.** In eight fixed-trace replays with 16 users and 96 legacy DMs/h, MeshCore confirmations within 10 s changed from 81.8% to 80.9% on shared backhaul. One-minute confirmations went from 96.3% to 97.4%. At 96 users and 576 DMs/h they went from 80.4% to 97.2% by a minute. A quiet link has less to gain.
- **Uncontrolled forwarding.** At 512 group posts/h and 384 DMs/h in the mixed replay, routing a group once reached 78.9% of remote listeners. Allowing both the original repeaters and the gateways to carry that group reached 73.5%. DM confirmations fell to 75.8%, below the original 78.7%. If the operator cannot suppress the second path for that group, keep it on the original route.
- **Ambiguous retries.** Normal mixed replay with shared backhaul gave 97.34% MeshCore confirmation. Treating every new client attempt as an echo reduced it to 77.91%. A single client attempt yielded 72.69%. Blocking legacy reception during the modeled co-sited backhaul transmissions reduced confirmation to 85.46%. These are distinct sensitivities. The base case assumes isolation and an adapter that distinguishes origin transmissions from relay copies.

## Forwarding contract

1. Configure one legacy channel and preset per service, either MeshCore US at SF7/62.5 kHz or Meshtastic MediumFast at SF9/250 kHz. Admit only the selected origin, direction, route or group. A gateway must be able to identify that service from available metadata. Otherwise leave it local. No protocol translation is assumed.
2. Send the legacy record to the site router over local Wi-Fi. A label selects a preinstalled authorized path or distribution tree on each link, following the [local label principle in RFC 3031](https://www.rfc-editor.org/rfc/rfc3031.html#section-3.13). The six bytes cover a two-byte label, two-byte ingress serial, one-byte hop budget and one-byte length. A branch emits at most one copy on each outgoing link. Renew the session before serial reuse.
3. Limit forwarding to three hops, 16 waiting records per next hop, a 30 s lifetime and 256 recent entries per ingress over 60 s. Drop on overload or expiry. Never put an old record in a native retransmission. No gateway retries, proxy receipts, automatic echoes or control traffic across the tunnel. A reply or a fresh client-originated attempt is a new input. Tunnel output cannot feed the tunnel again.
4. Use one fixed schedule per additional radio. At SF9/500 kHz a 216-byte frame takes 325.888 ms. A 128-byte frame takes 203.008 ms. With 30 ms guards, 24 turns of 410 ms or 40 turns of 250 ms fit in 10 s. Alternating disjoint pairs gives six or ten two-way exchanges per link. A single reinforced link gets twelve or twenty.
5. Allow 24 bytes of outer framing and six bytes per tunneled record. Dedicated compact paths accept at most **98 raw legacy bytes**. Reject larger records before enqueueing so they cannot stall the queue. A 216-byte path accepts 186 bytes. No fragmentation is modeled. The modeled text sizes of 16, 32 and 64 bytes fit both. A real adapter must test the complete serialized length.
6. To undo a cutover, stop admitting the selected service at both ends, let old tunnel records expire, then restore the original route. Leave local access operating. This is an operator recommendation. The dynamic rollback procedure itself has not been simulated.

The channel example uses a keyed permutation of 32 nominal centers with overlapping positions removed for the selected legacy carrier. Tests bound modeled packet durations and the study's transmit budgets. They do not establish receiver isolation, regulatory compliance, link margin or actual site coverage.

## What the controller changes

Across all 24 short dedicated trials with ordinary Wi-Fi, the native DM and alarm outcome digests matched the paired controls. For the surge workload the control returned **67,081/67,374** native DM proofs, delivered **55,561/56,320** ordinary readings and delivered **1,536/1,536** alarms. Weak-client confirmations in the cut population were 4,231/4,272. These are the same native inputs reused across plans and legacy modes.

For MeshCore, aggregate legacy transmit time fell from 2,126 to 1,094 radio-seconds/h and the new ring added 376. For MediumFast, it fell from 1,998 to 1,296 and the ring added 461. These values sum transmitters over the entire four-hour run. They cannot be interpreted as occupancy at one receiver.

With an artificial **500 ms transmit buffer hold**, unpaced MeshCore sharing missed 2,014 native Wi-Fi deadlines over the four surge runs. At each site, spacing gateway transfers by at least 503 ms protected the other four transmit buffers. Discard a gateway transfer after four seconds of waiting. When that limit becomes costly, put up to four records in the same direction into one pending transfer, at most 512 bytes, before it starts. A single Wi-Fi loss drops the entire bundle.

| 3,072 legacy DMs/h, dedicated compact ring under buffer stress | Wait-limit drops | Confirmed in 10 s | Confirmed in 60 s |
|---|---:|---:|---:|
| MeshCore, spaced | 5,394 | 66.3% | 94.4% |
| MeshCore, spaced and bundled | 0 | 86.2% | 97.2% |
| MediumFast, spaced | 2,692 | 69.8% | 83.1% |
| MediumFast, spaced and bundled | 0 | 78.7% | 84.8% |

Each row counts 12,426 inter-area DMs over eight scored hours. Wait-limit drops use all 16 simulated hours. Forwarding queues still overflowed 11 and 51 times in the bundled cases. The buffer hold is a deliberate stress input. It is separate from the standard 3 ms Wi-Fi transfer with 0.1% loss.

## Limits and reproduction

The [MeshCore message constructor](https://github.com/meshcore-dev/MeshCore/blob/main/src/helpers/BaseChatMesh.cpp#L423-L457) and [companion timeout](https://github.com/meshcore-dev/MeshCore/blob/main/examples/companion_radio/MyMesh.cpp#L809-L817) inform the model. Three attempts are an application assumption. A 16-byte direct text has an estimated first timer of 5.436 s for three hashes, 4.202 s for two. A sender can time out earlier when the visible path shrinks. First timer counts only the first attempt's timely receipt. Ten- and sixty-second measures allow later endpoint receipts, once per DM. An actual application may stop matching late proofs sooner.

For MediumFast, the simulator approximates [source and relay attempt limits](https://github.com/meshtastic/firmware/blob/develop/src/mesh/NextHopRouter.h#L100-L105), [implicit acknowledgements](https://github.com/meshtastic/firmware/blob/develop/src/mesh/ReliableRouter.cpp#L59-L83), [repeated packets](https://github.com/meshtastic/firmware/blob/develop/src/mesh/NextHopRouter.cpp#L137-L165) and [timeout behavior](https://github.com/meshtastic/firmware/blob/develop/src/mesh/RadioInterface.cpp#L775-L789). It allows up to five source attempts and three on a learned relay hop. An overheard relay may stop a retry without earning confirmation. A local Wi-Fi handoff produces no such echo. The model conservatively suppresses a second recipient ACK for a repeated remote packet ID. The assumed contention window and fixed delays are approximations.

Legacy paths are already known. This experiment does not implement path discovery, firmware parsers, key handling or actual gateway permissions. The offered DMs are independent, with half leaving the area in expectation. One quarter of clients subscribe. Each four-hour trial scores offers in its middle two hours. A legacy DM that fails does not suppress a later offer. Native conversations retain their own reply dependencies, workloads and deadlines from the [outage study](loracell-outage.md).

- `replay` runs 1,280 trials against eight fixed traces. Gateway choices cannot perturb the native outcomes.
- `lan` runs 176 trials with normal Wi-Fi. `joint` runs 216 with retained buffers. Both run the host-compiled R2 controller for queue and transfer decisions with 192 entries, six receive buffers and five transmit buffers. The gateway and RF model run in Python. The four matched seeds per coupled scenario reuse the same population.
- Sharing a successful native transmission adds a conditional erasure probability of `1 − 0.97^(added airtime / 203.008 ms)` to the entire frame. This is a sensitivity assumption. Dedicated backhaul avoids that shared exposure. The site interconnect remains shared.

Run from the LoRaCell root with Python 3.11 and a C11 compiler. The first command prints the saved operator comparison. The second checks all totals. The third regenerates the full sweep into a separate directory.

```sh
python3.11 -B tools/loracell_migration.py --engine lan --cases surge --table \
  --summarize docs/loracell-migration-seeds.csv
python3.11 -B tools/loracell_migration.py --engine all \
  --summarize docs/loracell-migration-seeds.csv | cmp - docs/loracell-migration.csv
out=$(mktemp -d)
python3.11 -B tools/loracell_migration.py --engine all --workers 5 \
  --per-seed "$out/runs.csv" > "$out/summary.csv"
cmp "$out/summary.csv" docs/loracell-migration.csv
cmp "$out/runs.csv" docs/loracell-migration-seeds.csv
```

Original simulation datasets © 2026 Jonathan Yantis, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Simulator code and documentation use the repository MIT license.
