# [MeshCore and Meshtastic compatibility · LoRaCell 1G](https://loracell.net/compatibility.html)

Explore proposed MeshCore and Meshtastic tunnels, shared gateway contacts and group bridges. Compare simulated migration strategies across 24 sites.

LoRaCell 1G proposes scheduled messaging over LoRa. Results come from simulations. Hardware operation, field coverage and compatibility with deployed radios remain unverified.

## Does a gateway acknowledgement prove delivery?

It may only mean the gateway heard a message. The proposed MeshCore and Meshtastic bridges need a separate recipient receipt to confirm end-to-end delivery.

## Planning example

In one simulated MeshCore exchange, 1,914 of 1,920 acknowledgements returned within a minute, but only 1,864 messages reached the LoRaCell recipient in that time.

[Follow a gateway message](https://loracell.net/compatibility.html#chat)

## Research

[Scaling LoRa Networks with LoRaCell 1G](https://loracell.net/loracell-1g-scaling-v2.pdf) · Jonathan Yantis · Second edition · 30 December 2026 · 14 pages

[Simulated deliveries and receipts](https://loracell.net/results.json)

[Original trials](https://loracell.net/loracell-service-seeds.csv) · Jonathan Yantis · CC BY 4.0

[Paired retry CSV](https://loracell.net/loracell-repair-order.csv) · Jonathan Yantis · CC BY 4.0
