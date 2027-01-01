# [MeshCore and Meshtastic compatibility · LoRaCell 2G (TDMA)](https://loracell.net/compatibility.html)

Explore LoRaCell 2G messaging with local mesh fallback. See how a trusted gateway could bridge DMs and groups on MeshCore or Meshtastic.

LoRaCell 2G (TDMA) is a proposed multi-protocol standard for LPWAN sensors and reliable messaging over LoRa. Network capacity, field coverage and gateway interoperability remain unverified on deployed networks.

## Can a LoRaCell 2G user roam back to MeshCore or Meshtastic?

Outside LoRaCell coverage, switch manually to a radio on the local mesh. A reachable, trusted gateway can relay approved DMs and group posts to LoRaCell 2G. Identities stay separate. Gateway acceptance alone does not prove recipient delivery.

## Planning example

In one simulated MeshCore exchange, 1,914 of 1,920 acknowledgements returned within a minute, but only 1,864 messages reached the LoRaCell recipient in that time.

[Follow a gateway message](https://loracell.net/compatibility.html#chat)

## Research

[Engineering data](https://loracell.net/engineering.csv) · Jonathan Yantis · CC BY 4.0

[Mesh comparison](https://loracell.net/compare.html) · [Original route](https://loracell.net/compat-before.csv) · [Tower upgrades](https://loracell.net/compat-handsets.csv) · Jonathan Yantis · CC BY 4.0

[Scaling LoRa Networks with LoRaCell 1G](https://loracell.net/loracell-1g-scaling-v2.pdf) · Jonathan Yantis · Second edition · 30 December 2026 · 14 pages

[Simulated deliveries and receipts](https://loracell.net/results.json)

[Original trials](https://loracell.net/loracell-service-seeds.csv) · Jonathan Yantis · CC BY 4.0

[Paired retry CSV](https://loracell.net/loracell-repair-order.csv) · Jonathan Yantis · CC BY 4.0
