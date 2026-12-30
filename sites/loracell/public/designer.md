# [Regional network designer · LoRaCell 1G](https://loracell.net/designer.html)

Model LoRaCell tower links, inter-network roaming, traffic policies and a peering link failure.

LoRaCell 1G proposes scheduled messaging over LoRa. Results come from simulations. Hardware operation, field coverage and compatibility with deployed radios remain unverified.

## What does the regional designer estimate?

It estimates direct message capacity including return receipts. Try a peering link failure and check the return path. The model assumes usable links and fixed background traffic.

## Planning example

In the 12-tower example, adding a dedicated radio at each hub raises the estimate from 3,880 to 4,040 direct messages per hour. This assumes adequate isolation. Check the remaining links before expecting a similar increase elsewhere.

[Review the example and assumptions](https://loracell.net/operators.html#capacity)

## Research

[Scaling LoRa Networks with LoRaCell 1G](https://loracell.net/loracell-1g-scaling-v2.pdf) · Jonathan Yantis · Second edition · 30 December 2026 · 14 pages

[Simulated deliveries and receipts](https://loracell.net/results.json)

[Original trials](https://loracell.net/loracell-service-seeds.csv) · Jonathan Yantis · CC BY 4.0

[Paired retry CSV](https://loracell.net/loracell-repair-order.csv) · Jonathan Yantis · CC BY 4.0
