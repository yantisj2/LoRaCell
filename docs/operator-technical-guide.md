# LoRaCell 2G (TDMA) operator guide

[Operator cases](operator-cases.md) · [Municipalities](#municipalities) · [MeshCore and Meshtastic](#meshcore-and-meshtastic) · [LoRaWAN fleets](#lorawan-fleets)

Start with a route and a deadline. A meter report needs a path to the district office. A crew message also needs airtime in the opposite direction for the recipient’s receipt. Those two services can share towers and still have different limits.

## Architecture

| Component | Design choice | What to verify |
| --- | --- | --- |
| Local access | Use scheduled LoRaCell radios for native clients. Keep existing mesh radios and LoRaWAN gateways at the edge. | Which devices can use each channel, and which traffic may leave the site? |
| Tower | Connect boards at one site over local Wi-Fi. Schedule LoRa transmissions between sites. | Can one radio receive while a nearby board transmits? Can the Wi-Fi transfer finish before the next radio slot? |
| Backbone | Map an approved service to a primary route and an optional detour. Budget the return path separately. | Where do routes share a link, and which queue fills first during a failure? |
| Directory | Keep a durable record of authorized clients and cache current assignments at serving sites. | What expires during a partition, and how does a restarted client regain admission? |

**Labels select a path.** In the [gateway design](loracell-compat.md), an incoming link and a short label identify the next link and outgoing label. For example, a relay might receive label 17 from the west and send label 42 north. Only a branch serving two destinations needs two outgoing copies. The labels are local, as in [MPLS](https://www.rfc-editor.org/rfc/rfc3031.html#section-3.13). The study assumes preinstalled routes. It does not run an MPLS control plane.

**The schedule determines when a packet moves.** [QK-TDMA](qk-cell.md) divides airtime into turns against a shared clock. A half-duplex radio can send or listen in a turn. The [feeder study](loracell-booked/findings.md) books the spreading factor in advance so both ends know which format to use. Budget time for retries, acknowledgements and schedule updates. Test recovery after a missed update.

**Implementation status.** The [R2 controller](loracell-r2.md) runs as compiled C on a host for queue admission, packing and Wi-Fi reservations. Simulation code supplies radio outcomes and routing. The [directory and restart plan](loracell-core/findings.md) is a design proposal. Live packet handling, radio timing and cross-vendor operation still require validation.

### What a tower needs to know

A crew member may move from a building to a district several miles away. Keep the [permanent address](loracell-interregion.md) stable. Its 32 bits identify the region (8), home network (9) and client (15). The serving cell can change. A colleague on the same home network can dial `1207` for `5/34/1207`. A visited network must verify that home context before accepting a short name.

The serving tower tracks the current attachment. Two [directory holders](loracell-core/findings.md) keep the durable registrations. The proposal requires SD storage on both above 1,024 registrations. Border routers decide which networks may exchange traffic, serve visitors or carry transit. For example, a city can let visiting crews exchange direct messages while keeping its operations group and meter readings local.

### How services share a link

| Service | Forwarding decision | Evidence of success |
| --- | --- | --- |
| Crew direct message | Schedule a path to the serving tower and reserve a return path. | The sender receives the recipient device’s receipt before the deadline. |
| Group dispatch | Forward to subscribed cells and replicate at branches. | Count each intended listener separately. A tower acknowledgement only covers the backhaul. |
| Native meter report | Stagger periodic wakeups and send to an authorized collector. | Count unique readings at the collector. Track the oldest missing sample. |
| Legacy tunnel | Admit a selected route or group and carry its original frame best effort. | Check the far client using its own protocol. A tunnel exit does not prove delivery. |

In the [legacy tunnel experiment](loracell-compat.md), six bytes carry the label, ingress sequence, remaining hops and length. A 216-byte parcel with 24 bytes of framing can carry one original frame of at most 186 bytes. A relay can forward that record using its local label table without interpreting the application payload. An unknown label, exhausted hop budget or expired record ends the attempt.

## Network design

[QK-TDMA](qk-v1.md) uses a 10-second beat. Each tower needs its own pulse-per-second reference and a valid time source. Place short-range cells inside busy buildings, medium-range cells at district hubs and longer-range links where the added airtime buys coverage. Use the [configuration examples](loracell-core/configuration.md) to trace the change from one radio sharing access and backhaul to separate radios at a hub.

| Symptom at peak load | First change to test | Check before expanding |
| --- | --- | --- |
| Local messages wait while the trunk is idle | Add access capacity at the busy site. | Check client distribution, antenna isolation and available channel positions. |
| Local traffic clears quickly but both districts queue at one relay | Dedicate a radio to backhaul there and schedule matching turns at its neighbors. | Measure forward and return airtime across the entire route. |
| Failure of one hub isolates both districts | Add an alternate physical path and authorize the detour. | Remove the hub and check whether the surviving links carry priority traffic. |

1. Draw the access sites, hubs and alternate links. Use the [regional designer](../sites/loracell/public/designer.html) to try a peering failure and inspect both directions. Its [capacity estimate](../sites/loracell/public/designer.md) assumes usable links and fixed background traffic. Survey the paths separately.
2. List peak messages, group sizes, reports and deadlines by site. Move the peak to another town and repeat. In a [24-site comparison](loracell-refresh/findings.md), the 36-radio layout added link capacity while each town retained one client radio. With shifting demand it missed 99% confirmation in all 12 runs. Check local access before buying more backhaul.
3. Compare the current route and proposed route with identical traffic. Record every planned delivery, including blocked replies. Separate local reception, district arrival, recipient delivery and the receipt reaching the sender. Report the worst site and failed runs alongside totals.

## Municipalities

**Example path** · Pump sensor → access tower → district hub → operations desk. Dispatch sends a separate message to the crew. The crew device returns a receipt through its serving tower.

Start with a normal reporting period, then synchronize the meter uploads and interrupt one hub link. Reserve opportunities for critical reports and receipts while allowing routine readings to drain. Track alarms reaching the district within 180 seconds, direct messages confirmed within 60 seconds and the age of the oldest waiting reading.

The [mixed-service study](lorawan-study.md) used 20 single-radio sites and four dual-radio hubs. It scored direct messages by conversation close, up to one hour from the opening message. A city requiring a one-minute response needs its own test. Log crew replies separately from device receipts.

## MeshCore and Meshtastic

**Example path** · MeshCore client → local MeshCore radio → LoRaCell route → remote MeshCore radio → recipient. Test Meshtastic separately with matching presets at both ends.

Select one route and suppress duplicate forwarding on its old path. The [migration model](loracell-migration.md) allows three hops, 30 seconds in transit and 16 waiting records per next hop. A 216-byte parcel leaves 186 bytes for one original frame after framing and tunnel overhead. Check the complete serialized frame before admitting it.

Compare client timeouts with receipts at 10 and 60 seconds. Include a link cut, a late receipt and a repeated message. If the gateway cannot distinguish retries from echoes, stop admitting that route, let queued records expire and restore the original path. This rollback remains untested. Review the [known acknowledgement issue](loracell-simulator-verification.md) before interpreting gateway status.

## LoRaWAN fleets

**Proposed path** · Meter → LoRaWAN gateway → local network and application servers → authorized application adapter → LoRaCell backbone → district application.

Keep device credentials and LoRaWAN acknowledgements within the existing deployment. Export only authorized reports with a source identifier, reading identifier, timestamp and expiry. Deduplicate at the district and count missing readings against a source log. Test a disconnected adapter, a burst after reconnect and a replayed report.

For 2,048 meters reporting every eight hours, staggered traffic averages 256 reports per hour. A synchronized batch offers all 2,048 together. Compare backlog and on-time arrivals for both patterns against the current route. The [native sensor study](loracell-dormant.md) limits each access radio to 2,048 dormant assignments. That limit applies only to its scheduled clients. The [LoRaWAN adapter and matched comparison](lorawan-study.md) remain proposed.

© 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
