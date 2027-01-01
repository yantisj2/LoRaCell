# LoRaCell 2G (TDMA) documentation

[Run the simulator](simulator.md) · [Read the 2G paper (PDF)](../papers/loracell-2g-v1.pdf) · [Check the sources](../papers/CHANGELOG.md)

Start with the [ad hoc guide](../ADHOCNET.md) for a few towers or the
[operator datasheet](../DATASHEET.md) for a regional network. The
[gateway guide](region1/gateways.md) explains how to add backhaul to a
MeshCore or Meshtastic network while keeping its existing clients.

The [five-second service profile](five-second/README.md) describes the
current simulator. The [indoor radio measurements](five-second/2027-01-01-radio.md)
cover individual links.

## Reproduce a result

| Question | Read | Inspect |
| --- | --- | --- |
| How many DMs get a receipt? | [Current five-second tests](../DATASHEET.md#messaging) | [Engineering trials](capacity/engineering.csv) |
| Where can I add a site? | [Region 1 expansion](region1/region1.md) | [Placement](region1/data/places.csv) |
| How do gateways share a tower? | [Coordinated radios](region1/coordination.md) | [Matched results](region1/data/validation-summary.csv) |
| How did earlier radio layouts compare? | [24-site comparison](loracell-refresh/findings.md) | [Individual trials](loracell-refresh/loracell-service-seeds.csv) |
| Does retry order matter? | [Paired replay](loracell-refresh/findings.md#when-two-retries-tie) | [99 runs](loracell-refresh/loracell-repair-order.csv) |
| What happens when a link fails? | [Backbone outage](loracell-outage.md) | [C controller](../tools/loracell_r2/controller.c) |
| What does the model miss? | [Verification and open issues](loracell-simulator-verification.md) | [Endpoint observer](../tools/test_loracell_e2e.py) |

The [online explorer](https://loracell.net/compare.html) and [offline build](../sites/loracell/PUBLISH.md)
display saved simulations. The [network designer](https://loracell.net/designer.html)
estimates capacity for a proposed layout.

## Follow a packet

1. **Client access.** [Timing and access](qk-cell.md), [standby](qk-standby.md)
   and [shared fallback](loracell-fallback.md) explain how clients share a radio.
2. **Tower routing.** [Radio placement](loracell-radio-scaling.md),
   [shared cells](loracell-pool.md) and [regional paths](loracell-routes.md)
   explore where traffic queues.
3. **Crossing networks.** [Addresses](loracell-interregion.md),
   [peering](loracell-peering.md) and [roaming](loracell-operator.md)
   separate a client’s identity from its serving cell.
4. **Returning a receipt.** [Delivery deadlines](loracell-delivery.md)
   and [recovery](loracell-recovery.md) distinguish message arrival,
   confirmation and multicast listener reach.

## Test a radio link

- [Choose a radio image](loracell-core/radio-images.md) for the HTV4 and T096.
  Check the board and requested chip drive before any installation.
- [Rehearse a trial](loracell-core/lab-recipes.md) with the virtual schedulers.
  The [two-node guide](two-node-test.md) covers the HTV4 and T096 bench.
- [Save a T096 visit over USB](loracell-core/diagnostics.md#reboot-recovery)
  to resume listening after a reboot. Check the expiry and revocation steps
  before leaving a client in the field.
- [Review a watch offline](loracell-core/field-gate.md) and compare it with
  [earlier measurements](two-node-results.md). Keep private keys and raw
  captures local. [Share a test case](loracell-core/sharing.md) after review.

## Operate and recover

- [BLE gateways](loracell-core/hotspot.md) let nearby messaging and sensor
  clients share a LoRa radio in the simulator.
- [Operator configuration](loracell-core/configuration.md) covers device roles,
  local Wi-Fi and dedicated backhaul. [Diagnostics](loracell-core/diagnostics.md)
  covers on-demand measurements.
- [Private ATAK discovery](loracell-core/private-discovery.md) models how an
  enrolled receiver can find a tower using GNSS and a shared discovery key.
- [Municipal service](capacity/qos-peering.md) and [sensor rescue](capacity/municipal-rescue.md)
  separate regional backup from a missed first hop.
- [Security review and key management](loracell-security.md) covers client
  enrollment, backbone and peer PSKs, multicast chat and lost radios.
- [Client messaging plan](loracell-client-messaging.md) proposes a native
  phone client and a way for friends on existing radios to join the pilot.
- [Dedicated ATAK service](loracell-atak.md) proposes crew tracking, shared
  points and confirmed check-ins. The [capacity check](loracell-atak-budget.md)
  estimates how much room two field sites have for position reports.
- [Legacy tunnels](loracell-compat.md), [chat gateways](loracell-gateway.md)
  and [migration](loracell-migration.md) model different levels of interoperability.
- [Admission and renewal](loracell-onboarding/findings.md),
  [cold restarts](loracell-cold/findings.md) and [staggered retries](loracell-stagger/findings.md)
  study 352 residents with the compiled controller.
- [Controller responsibilities](loracell-r2.md), [memory estimates](loracell-memory.md)
  and [hardware references](ptob-sources.md) describe prototype constraints.

## Earlier studies

Some linked studies retain their original titles and timing assumptions
because published papers cite those exact files. Use the
[2G operator datasheet](../DATASHEET.md) for current planning figures.

The [frozen QK v1 study](qk-cell-v1.md) and [manifest](qk-cell-v1.sha256)
preserve an earlier model. Individual study reports describe their own
parameters. Use the [comparison ledger](loracell-refresh/findings.md)
for the archived 24-site examples. See [paper editions](../papers/CHANGELOG.md)
and [source credits](../PROVENANCE.md) for provenance.
