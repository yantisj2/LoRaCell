# [LoRaCell 1G · A cellular network built on LoRa](https://loracell.net/)

Explore LoRaCell, a proposed cellular network over LoRa. Plan tower links, see how MeshCore and Meshtastic gateways could work and compare simulated traffic.

LoRaCell 1G proposes scheduled messaging over LoRa. Results come from simulations. Hardware operation, field coverage and compatibility with deployed radios remain unverified.

## What does a confirmation mean?

A recipient receipt must return to the sender. Count every planned direct message, including replies that never started because an earlier message was lost.

## Planning example

At 8,439 planned direct messages per hour across 24 sites, 28 radios delivered 201,551 of 202,536 planned messages. Senders got 157,203 receipts within a minute and 200,876 by the deadline one hour after each conversation began. With both 24 and 28 radios, 9/12 runs reached 99% confirmation. Serving the oldest transmission first on tied retries reduced both to 8/12. With 36 radios, 0/12 reached 99% in either test. With 48, 10/12 did. Where the radios serve clients matters as well as how many are installed.

[Compare paired runs](https://loracell.net/#deliveryUpgrades)

## Research

[Scaling LoRa Networks with LoRaCell 1G](https://loracell.net/loracell-1g-scaling-v2.pdf) · Jonathan Yantis · Second edition · 30 December 2026 · 14 pages

[Simulated deliveries and receipts](https://loracell.net/results.json)

[Original trials](https://loracell.net/loracell-service-seeds.csv) · Jonathan Yantis · CC BY 4.0

[Paired retry CSV](https://loracell.net/loracell-repair-order.csv) · Jonathan Yantis · CC BY 4.0
