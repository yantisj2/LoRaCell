# [Repeater operator guide · LoRaCell 1G](https://loracell.net/operators.html)

Explore a phased upgrade for MeshCore and Meshtastic repeater networks. Compare scheduled routes, message receipts and radio capacity in the LoRaCell simulations.

LoRaCell 1G proposes scheduled messaging over LoRa. Results come from simulations. Hardware operation, field coverage and compatibility with deployed radios remain unverified.

## How can a repeater group compare routes?

Choose two sites and a busy hour. Count planned messages, deliveries and receipts by the same deadline. Repeat the comparison with a backbone link down.

## Planning example

In 32 simulated outages, conversations opened during a 15-minute break and involving a weak client accounted for 31,572 planned direct messages. Home rescue returned 315 additional receipts by the one-hour deadline. Only 71.76% were confirmed before restoration.

[Check receipt deadlines](https://loracell.net/operators.html#receipts)

## Research

[Scaling LoRa Networks with LoRaCell 1G](https://loracell.net/loracell-1g-scaling-v2.pdf) · Jonathan Yantis · Second edition · 30 December 2026 · 14 pages

[Simulated deliveries and receipts](https://loracell.net/results.json)

[Original trials](https://loracell.net/loracell-service-seeds.csv) · Jonathan Yantis · CC BY 4.0

[Paired retry CSV](https://loracell.net/loracell-repair-order.csv) · Jonathan Yantis · CC BY 4.0
