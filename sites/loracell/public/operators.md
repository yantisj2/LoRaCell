# [Repeater operator guide · LoRaCell 2G (TDMA)](https://loracell.net/operators.html)

Plan a MeshCore or Meshtastic upgrade. Explore LoRaCell in-band diagnostics, simulated route capacity and plans for an optional SD-WAN management console.

LoRaCell 2G (TDMA) is a proposed multi-protocol standard for LPWAN sensors and reliable messaging over LoRa. Network capacity, field coverage and gateway interoperability remain unverified on deployed networks.

## Which in-band diagnostics can operators use today?

The field prototype supports authenticated snapshots and one-minute watches from the tower CLI. A LoRaCell client returns a 16-byte summary or a 50-byte extended report. A T096 with a visit saved over USB can resume listening after reboot once GNSS time confirms the visit is still valid. The optional SD-WAN management console is planned.

## Planning example

In 32 simulated outages, conversations opened during a 15-minute break and involving a weak client accounted for 31,572 planned direct messages. Home rescue returned 315 additional receipts by the one-hour deadline. Only 71.76% were confirmed before restoration.

[Check receipt deadlines](https://loracell.net/operators.html#receipts)

## Research

[Engineering data](https://loracell.net/engineering.csv) · Jonathan Yantis · CC BY 4.0

[Mesh comparison](https://loracell.net/compare.html) · [Original route](https://loracell.net/compat-before.csv) · [Tower upgrades](https://loracell.net/compat-handsets.csv) · Jonathan Yantis · CC BY 4.0

[Planning a shared LoRa network](https://loracell.net/loracell-2g-v1.pdf) · Jonathan Yantis · 2G first edition · 1 January 2027 · 17 pages

[Simulated deliveries and receipts](https://loracell.net/results.json)

[Original trials](https://loracell.net/loracell-service-seeds.csv) · Jonathan Yantis · CC BY 4.0

[Paired retry CSV](https://loracell.net/loracell-repair-order.csv) · Jonathan Yantis · CC BY 4.0
