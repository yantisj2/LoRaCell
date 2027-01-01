# What happens when one town generates 38% of the messages?

Earlier simulation · [Current LoRaCell 2G (TDMA) planning figures](../DATASHEET.md)

At 8,444 planned private messages per hour, the four-town control confirmed 99.44% with 36 radios. Concentrating the same number of messages and varying demand over time reduced confirmations to 89.77%. With 48 radios, the uneven replay confirmed 99.06% overall and 98.97% in the busier hour. Three of twelve runs missed 99%.

These are offline LoRaCell 2G experiments with the QK-TDMA candidate. The results describe the [simulator](../tools/loracell_dynamic.py). They do not establish field delivery, a capacity guarantee, radio isolation or timing qualification.

The [delivery deadline study](loracell-delivery.md) keeps these controls and tests revised one-radio schedules, selective upgrades, and regional group reception through one hour.

## One radio per site, then more at the busy sites

All models serve the same 416 clients at 24 sites. Each of four hubs has one town and four smaller extensions. The backbone is a star, a line or a ring. Each mesh preset uses one shared channel with 24 repeaters. Local mesh users can communicate directly. LoraCell always uses a tower, even within one cell. Equal radio counts still give the systems different channel access, synchronization and forwarding rules.

| Plan | Radios per hub | Per town | Per small site | What changes |
|---|---:|---:|---:|---|
| 24 | 1 | 1 | 1 | Client access, rotating SF7 feeders and one alternating-direction SF9 backbone exchange per beat share one board. |
| 36 | 3 | 2 | 1 | Each town has a separate SF9 feeder, three assigned client uplink opportunities and selective repeats. Hubs rotate two SF7 lanes. |
| 36 with faster links | 3 | 2 | 1 | Raise scheduled SF9 exchanges per town from three to nine and backbone rounds from six to twelve per 10 seconds. |
| 48 | 5 | 3 | 1 | Keep the faster schedule. Add a third rotating SF7 lane, separate the town feeder at the hub and transmit private downlinks in parallel at the town. |

The [radio layouts](../tools/loracell_equal.py) keep clients on one radio. Two fixed groups of 12 clients at each town listen to different carriers in six private downlink windows. All 24 share the control channel and three common downlink windows. Staging the second downlink uses the local Wi-Fi model. There is no Internet route between sites. The 24-to-36 change combines schedule and hardware improvements. The faster 36-radio control separates additional backhaul exchanges from the combined hardware changes at 48.

All towers have their own PPS reference. The model uses 30 ms guards, four feedback opportunities, full schedules every 60 seconds and no extra link gain. The 50% simulation budget checks radio TX over 361 ten-second beats. At 48 radios the model tracks each board separately and preserves total site TX in `peak_site_tx_s`. The other layouts conservatively check the whole site against the same cap. Separate timing-carrier airtime is outside this comparison. These checks do not certify regional dwell or regulatory compliance. Parallel operation assumes adequate RF isolation and geographic frequency reuse. The [two-venue channel test](loracell-cadence.md) does not establish a collision-free frequency plan for all 24 sites.

## Demand derived from relay observations

The [Capital District Mesh dashboard](https://cdme.sh/repeaters) lists relay activity. On December 29, 2026 at 21:53:50 UTC its [live feed](https://cdme.sh/nodes.php) contained 380 entries. The top 19 accounted for 87,503 of 179,179 relays in 24 hours (48.84%). The final hour had 12,065 relays, or 1.66 times the mean of the other 23 hours. The feed changes over time. The snapshot SHA-256 was `95e5e851e616903042ad4c5767f142d416cfd2bbc5c9558f981680c9a3f8fdaa`. Only aggregate weights enter the experiment.

1. Sort by descending 24-hour count, retaining feed order for ties. Split the rows at boundaries `round(j * 380 / 24)` and sum the 24-hour and last-hour counts in each bin. The generator embeds both vectors. Map the four largest bins to the towns, the next four to the hubs and the rest to smaller sites. This placement is an assumption.
2. Keep the control's number of conversations, local versus intersite mix and response delays. Weight each scored conversation's start by the previous 23-hour hourly mean versus the latest hour. Use the corresponding spatial weights to select the origin and, for intersite messages, a different destination. Partners alternate over six planned messages.
3. Give each area a five-minute peak. The [Bellevue G2 logs](https://mikecarper.github.io/MeshCore/power_saving/) report 65 transmissions during a busy five minutes and 21,961 over 46.57 hours. Use the ratio `65 * 12 * 46.57 / 21961` (1.65) and weight each remaining interval by `(12 - ratio) / 11`. Stagger peak times across four groups and move them by five intervals each hour.

Relays include control, retries and forwards generated elsewhere. A well-placed transit repeater can have many relays and few local senders. Mapping relay counts to local demand deliberately stresses the busiest town. The source networks do not supply the test DM rates or end-to-end receipts. The four-town control and the shifting scenario differ in both space and time, so their difference cannot be attributed solely to bursts.

## How to read the results

At each of seven loads, four seeds replay on all three graphs and seven configurations, for 588 runs. An hour of warm-up precedes two scored hours and a final hour lets conversations finish. The generator checks identical conversation traces across models and graphs within each seed. The 12 runs per configuration and load share four traffic traces. The pooled percentage is the ratio of total receipts to total planned DMs. Later replies blocked by a missing delivery stay in the denominator. The deadline is one hour from the first DM. A conversation belongs to the hour of its opener. A DM belongs to the site of its sender.

| Planned DMs/h | 24 | 36 | 36 faster | 48 | MeshCore US | Meshtastic MediumFast | Meshtastic LongFast | Runs meeting 99% with 48 radios |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 692 | 99.89% | 99.89% | 99.94% | 99.89% | 69.76% | 77.36% | 61.77% | 12/12 |
| 1,418 | 94.55% | 99.91% | 99.89% | 99.88% | 66.41% | 72.20% | 59.70% | 12/12 |
| 2,804 | 74.24% | 99.75% | 99.71% | 99.76% | 65.00% | 69.46% | 57.54% | 12/12 |
| 5,630 | 65.03% | 98.91% | 98.90% | 99.48% | 61.81% | 64.52% | 44.69% | 12/12 |
| 7,049 | 58.85% | 93.05% | 93.08% | 99.24% | 61.15% | 63.31% | 40.30% | 11/12 |
| 8,444 | 53.34% | 89.77% | 89.65% | 99.06% | 60.38% | 61.81% | 37.37% | 9/12 |
| 11,279 | 47.39% | 86.19% | 86.06% | 93.73% | 59.30% | 57.07% | 33.00% | 0/12 |

At 8,444 DMs/h the biggest town accounts for 37.90% of planned messages. The 36-radio layout confirms 78.77% there and 96.48% everywhere else. Faster links improve ten-second intersite delivery from 18.80% to 38.22% while overall confirmation stays near 90%. The 48-radio layout confirms 99.14% in that town and 99.01% elsewhere. It delivers 80.96% of local and 47.42% of intersite DMs within ten seconds. Only 85.26% of all planned DMs have a receipt within one minute.

All comparisons include 8,320 routine readings, 192 critical sensor reports and 192 urgent messages per hour, plus weather and group posts. At 8,444 DMs/h the 48-radio layout collects 98.29% of routine readings. Regional group posts reach 83.70% of intended listeners within a minute. Group and sensor traffic use separate denominators. See the [field audit](loracell-field-audit.md) for mesh model limitations and the [earlier 99% study](loracell-reliability.md) for the evenly loaded control.

## Reproduction

Use the [offline commands](../sites/loracell/PUBLISH.md#reproduce-the-fixed-radio-controls) and the [site](../sites/loracell/public/index.html). Source code and ordinary documentation are MIT. Original simulation datasets are CC BY 4.0, Jonathan Yantis. External observations retain their source terms.

- [Shifting load](loracell-dynamic.csv) and [individual runs](loracell-dynamic-seeds.csv)
- [Four-town 24 and 48 radio controls](loracell-equal.csv) and [individual runs](loracell-equal-seeds.csv)
- [Four-town faster links](loracell-faster.csv) and [individual runs](loracell-faster-seeds.csv)
- [Four-town 36 radios](loracell-selective.csv) and [mesh controls](loracell-receiver.csv)
