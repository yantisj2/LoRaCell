# LoRaCell documentation

Start with the [simulator guide](simulator.md) for a runnable experiment or
the [second edition paper](../papers/loracell-1g-scaling-v2.pdf) for the
architecture. [LoRaCell 1G](../README.md) is a proposal. The studies here
test different assumptions and populations.

## Reproduce a result

| Question | Read | Inspect |
| --- | --- | --- |
| How many DMs get a receipt? | [24-site comparison](loracell-refresh/findings.md) | [Individual trials](loracell-refresh/loracell-service-seeds.csv) |
| Does retry order matter? | [Paired replay](loracell-refresh/findings.md#when-two-retries-tie) | [99 runs](loracell-refresh/loracell-repair-order.csv) |
| What happens when a link fails? | [Backbone outage](loracell-outage.md) | [C controller](../tools/loracell_r2/controller.c) |
| What does the model miss? | [Verification and open issues](loracell-simulator-verification.md) | [Endpoint observer](../tools/test_loracell_e2e.py) |

The [online explorer](https://loracell.net/) and [offline build](../sites/loracell/PUBLISH.md)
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

## Operate and recover

- [Legacy tunnels](loracell-compat.md), [chat gateways](loracell-gateway.md)
  and [migration](loracell-migration.md) model different levels of interoperability.
- [Admission and renewal](loracell-onboarding/findings.md),
  [cold restarts](loracell-cold/findings.md) and [staggered retries](loracell-stagger/findings.md)
  study 352 residents with the compiled controller.
- [Controller responsibilities](loracell-r2.md), [memory estimates](loracell-memory.md)
  and [hardware references](ptob-sources.md) describe prototype constraints.

## Earlier studies

The [frozen QK v1 study](qk-cell-v1.md) and [manifest](qk-cell-v1.sha256)
preserve an earlier model. Individual study reports describe their own
parameters. Use the [comparison ledger](loracell-refresh/findings.md)
for the current 24-site examples. See [paper editions](../papers/CHANGELOG.md)
and [source credits](../PROVENANCE.md) for provenance.
