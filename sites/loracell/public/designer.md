# [Regional network designer · LoRaCell 2G (TDMA)](https://loracell.net/designer.html)

Model LoRaCell tower links, inter-network roaming, traffic policies and a peering link failure.

LoRaCell 2G (TDMA) is a proposed multi-protocol standard for LPWAN sensors and reliable messaging over LoRa. Network capacity, field coverage and gateway interoperability remain unverified on deployed networks.

## What does the regional designer estimate?

It estimates direct message capacity including return receipts. Try a peering link failure and check the return path. The model assumes usable links and fixed background traffic.

## Planning example

In the 12-tower example, adding a dedicated radio at each hub raises the estimate from 3,880 to 4,040 direct messages per hour. This assumes adequate isolation. Check the remaining links before expecting a similar increase elsewhere.

[Review the example and assumptions](https://loracell.net/operators.html#capacity)

## Research

[Engineering data](https://loracell.net/engineering.csv) · Jonathan Yantis · CC BY 4.0

[Mesh comparison](https://loracell.net/compare.html) · [Original route](https://loracell.net/compat-before.csv) · [Tower upgrades](https://loracell.net/compat-handsets.csv) · Jonathan Yantis · CC BY 4.0

[Scaling LoRa Networks with LoRaCell 1G](https://loracell.net/loracell-1g-scaling-v2.pdf) · Jonathan Yantis · Second edition · 30 December 2026 · 14 pages

[Simulated deliveries and receipts](https://loracell.net/results.json)

[Original trials](https://loracell.net/loracell-service-seeds.csv) · Jonathan Yantis · CC BY 4.0

[Paired retry CSV](https://loracell.net/loracell-repair-order.csv) · Jonathan Yantis · CC BY 4.0
