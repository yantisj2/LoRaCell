# LoRaCell 2G (TDMA) · One LoRa backbone for crews and sensors

*Operator cases for review · LoRaCell is a proposal. The results below come from simulations. [Field performance and gateway interoperability remain open](loracell-simulator-verification.md).*

LoRaCell aims to do for LoRa what [MPLS did for IP networks](https://www.rfc-editor.org/rfc/rfc3031.html#section-3.13). Operators could carry several services over one backbone while keeping each client protocol at the edge.

In the [proposed label-switched core](loracell-compat.md), a gateway assigns a short label to traffic approved for a route. Each tower swaps the label for the next hop. A group message crosses a shared link once and splits only where the paths diverge. That leaves airtime for other traffic on the shared link.

[Explore the architecture and network design](operator-technical-guide.md)

## Municipalities | Connect a water alert to the crew response

A pump station reports rising water. Public works sends a crew to inspect it. The city needs the reading at the district office and a receipt back at dispatch while routine meter reports keep coming in.

The city could schedule all three services over the same tower links, reserving airtime for alerts and return receipts. A pilot could time alert delivery and the return receipt during a meter upload. The receipt confirms delivery to a device. The crew still needs to reply.

In [eight busy 24-site simulations](lorawan-study.md), all 3,072 critical reports arrived within three minutes. Senders received receipts for 134,038 of 135,096 planned direct messages before each conversation’s one-hour deadline. Only five runs reached 99% confirmation.

[Plan the municipal pilot](operator-technical-guide.md#municipalities)

## MeshCore and Meshtastic operators | Start with one busy route

Two towns have good local coverage, but messages between them often go unconfirmed. Operators could put a gateway at each end of the busy route and leave local conversations on their usual channels. Both ends must use the same protocol and preset.

In [four matched runs per configuration](loracell-migration.md), moving one route onto an existing LoRaCell backbone improved one-minute confirmations across all four areas. Each configuration faced the same 6,130 inter-area messages. MeshCore US confirmations rose from **57.3% to 76.0%** and Meshtastic MediumFast from **66.5% to 74.6%**. The first field test would check receipt timing on actual clients.

[Trace the gateway route](operator-technical-guide.md#meshcore-and-meshtastic)

## LoRaWAN fleet operators | Add a path out of a remote district

A utility collects thousands of meter readings locally. Getting them back to operations from a valley with limited internet service is the hard part. A [proposed application adapter](lorawan-study.md) would pass selected reports from a local LoRaWAN deployment onto the same tower links used by maintenance crews. The utility would keep its LoRaWAN gateways, network server and device credentials.

In the [eight runs cited for municipalities](loracell-dormant.md), 32,351 native LoRaCell sensors staggered their reports. Across those runs, 64,192 of 64,733 readings reached the district by the study deadline, including 15,813 of 16,230 on weak links. A LoRaWAN pilot would need to test the adapter and compare on-time arrivals against the utility’s current route.

[Design the LoRaWAN handoff](operator-technical-guide.md#lorawan-fleets)

© 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
