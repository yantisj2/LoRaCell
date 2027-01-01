# [Network capacity · LoRaCell 2G (TDMA)](https://loracell.net/engineering.html)

Size LoRaCell sites and backhaul using simulated service rates. Compare municipal alert reliability, priority dispatch and routine traffic during link failures.

LoRaCell 2G (TDMA) is a proposed multi-protocol standard for LPWAN sensors and reliable messaging over LoRa. Network capacity, field coverage and gateway interoperability remain unverified on deployed networks.

## How should an operator size a busy network?

Check cell access, backhaul and return receipts separately. Reserve capacity for authorized alerts and urgent messages, then measure how much routine work still arrives.

## Planning example

With a backup link, 18,430 of 18,432 alert copies were confirmed within 180 seconds. Twenty-three of twenty-four simulated runs met the 99.9% delivery target.

[Inspect municipal service tiers](https://loracell.net/engineering.html#municipal)

## Research

[Engineering data](https://loracell.net/engineering.csv) · Jonathan Yantis · CC BY 4.0

[Mesh comparison](https://loracell.net/compare.html) · [Original route](https://loracell.net/compat-before.csv) · [Tower upgrades](https://loracell.net/compat-handsets.csv) · Jonathan Yantis · CC BY 4.0

[Scaling LoRa Networks with LoRaCell 1G](https://loracell.net/loracell-1g-scaling-v2.pdf) · Jonathan Yantis · Second edition · 30 December 2026 · 14 pages

[Simulated deliveries and receipts](https://loracell.net/results.json)

[Original trials](https://loracell.net/loracell-service-seeds.csv) · Jonathan Yantis · CC BY 4.0

[Paired retry CSV](https://loracell.net/loracell-repair-order.csv) · Jonathan Yantis · CC BY 4.0
