# [BLE, MeshCore and Meshtastic gateways · LoRaCell 2G](https://loracell.net/compatibility.html)

Share one LoRa radio among BLE phones and sensors, or link MeshCore and Meshtastic networks through LoRaCell 2G. Compare simulated delivery and gateway limits.

LoRaCell 2G (TDMA) is a proposed multi-protocol standard for LPWAN sensors and reliable messaging over LoRa. Network capacity, field coverage and gateway interoperability remain unverified on deployed networks.

## Can a LoRaCell 2G user roam back to MeshCore or Meshtastic?

Outside LoRaCell coverage, switch manually to a radio on the local mesh. A reachable, trusted gateway can relay approved DMs and group posts to LoRaCell 2G. Identities stay separate. Gateway acceptance alone does not prove recipient delivery.

## Planning example

In one simulated MeshCore exchange, 1,914 of 1,920 acknowledgements returned within a minute, but only 1,864 messages reached the LoRaCell recipient in that time. In a separate simulation, two BLE gateways each served four clients. The share of DMs delivered in ten seconds was 94.53% at SF7, 94.06% at SF9 and 80.83% at SF10. At each setting, all 1,920 DMs returned receipts within three minutes and all 768 sensor reports reached the tower. [BLE gateway](https://loracell.net/compatibility.html#ble) · [Trials](https://loracell.net/hotspot-trials.csv)

[Follow a gateway message](https://loracell.net/compatibility.html#chat)

## Research

[Engineering data](https://loracell.net/engineering.csv) · Jonathan Yantis · CC BY 4.0

[Mesh comparison](https://loracell.net/compare.html) · [Original route](https://loracell.net/compat-before.csv) · [Tower upgrades](https://loracell.net/compat-handsets.csv) · Jonathan Yantis · CC BY 4.0

[Planning a shared LoRa network](https://loracell.net/loracell-2g-v1.pdf) · Jonathan Yantis · 2G first edition · 1 January 2027 · 17 pages

[Simulated deliveries and receipts](https://loracell.net/results.json)

[Original trials](https://loracell.net/loracell-service-seeds.csv) · Jonathan Yantis · CC BY 4.0

[Paired retry CSV](https://loracell.net/loracell-repair-order.csv) · Jonathan Yantis · CC BY 4.0
