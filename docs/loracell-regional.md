# LoRaCell 2G (TDMA) · Regional traffic under load

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

Jonathan Yantis · Candidate simulation · MIT code and text · CC BY 4.0 datasets

[Open the local explorer](../sites/loracell/public/compare.html#limits) · [Reproduce the studies](../sites/loracell/PUBLISH.md) · [Original hardware comparison](loracell-radio-scaling.md)

## When the four towns fill up

The [24-site sweep](loracell-overload.csv) holds the four-town layout and traffic mix fixed. The [individual runs](loracell-overload-seeds.csv) cover 12 loads, three backbone shapes and four protocols or presets. Each point pools four paired seeds, with eight scored hours. The lower three scenarios on the opening page use eight seeds and change the distribution of traffic and radios. Compare loads within the sweep when estimating capacity.

| Planned DMs/h | LoraCell confirmed by close | Confirmed within 60 s | Confirmed DMs/h | Routine readings collected |
|---:|---:|---:|---:|---:|
| 5,630 | 99.43–99.53% | 77.58–79.54% | 5,598–5,604 | 98.23–98.46% |
| 7,049 | 98.95–99.20% | 62.74–62.81% | 6,974–6,992 | 98.15–98.29% |
| 7,778 | 97.43–97.98% | 47.15–50.18% | 7,578–7,621 | 97.75–97.81% |
| 8,444 | 92.86–93.49% | 33.42–36.36% | 7,841–7,894 | 97.24–97.37% |
| 11,279 | 64.59–64.91% | 12.87–13.35% | 7,286–7,321 | 95.71–95.76% |
| 22,463 | 29.60–29.80% | 4.09–4.40% | 6,650–6,695 | 94.06–94.13% |

Ranges span the star, line and ring pooled estimates. At 8,444 planned DMs/h the individual LoraCell trials ranged from 91.38% to 95.53% confirmed. The highest tested confirmation count occurred at this load. The 95% crossing is bracketed by observations. It is a diagnostic threshold chosen for the chart. These runs do not resolve an exact limit.

The lead over MeshCore peaked at 36.1–36.3 percentage points around 6,371 planned DMs/h. The gap narrows as replies start to stall. At the highest load on the star, 87,342 of 179,700 planned LoraCell DMs never reached submission, 25,311 more failed to arrive and 13,847 arrived without proof. The other 53,200 returned a receipt. Local delivery matters here. MeshCore confirmed 107,969 local and 1,455 regional DMs, compared with 28,596 local and 24,604 regional DMs on LoraCell. The latter still left nearly two thirds of regional DMs unconfirmed.

The [load generator](../tools/loracell_overload.py) scales the planned DM rate at every site proportionally. Each of the four hilltops, four towns and 16 quiet extensions keeps its respective 35%, 65% or 25% local share, subject to rounding to whole conversations. All configurations have 416 clients and 8,320 routine sensor reports per hour, plus priority and group traffic. LoraCell uses 36 radios with the original town schedule. Each simplified mesh uses 24 single-channel repeaters and permits direct local paths. The three-opportunity study below uses a different population and cannot be used to infer its overload threshold from this curve.

## Three opportunities on 36 sites

[Regional comparison](loracell-regional.csv) · [Individual runs](loracell-regional-seeds.csv) · [Simulator](../tools/loracell_regional.py) · [Two-venue origin of the schedule](loracell-cadence.md)

Six medium-range hilltops form two triangles with two crossings. Their 30 smaller sites split 9/4/2 and 8/4/3. The same 624 clients plan 95,502 DMs across 16 scored hours per layout, including 44,064 at the same site and 51,438 between sites. Of the latter, 29,688 cross the valley divide. Every layout also sees 199,680 routine sensor readings, 4,608 priority alarms, 4,608 urgent messages and 75,640 intended regional group receptions. Group posts have no endpoint receipts.

| Layout | Radios | Local ≤10 s | Between sites ≤10 s | All confirmed | Routine readings | TX radio-seconds/h |
|---|---:|---:|---:|---:|---:|---:|
| One radio each | 36 | 76.87% | 0.29% | 55.50% | 83.50% | 8,546 |
| Original four towns | 50 | 70.38% | 17.62% | 99.46% | 97.95% | 11,837 |
| Four assigned | 50 | 88.08% | 21.55% | 99.58% | 97.94% | 11,956 |
| Four with faster town links | 50 | 88.06% | 31.67% | 99.55% | 98.03% | 13,110 |
| Four with faster backbone too | 50 | 88.20% | 43.39% | 99.53% | 98.03% | 13,769 |
| Six with faster links | 54 | 89.71% | 54.21% | 99.56% | 98.63% | 14,716 |
| MeshCore US | 36 | 99.19% | 16.51% | 50.26% | 53.27% | 6,189 |
| Meshtastic MediumFast | 36 | 99.75% | 18.65% | 53.30% | 40.21% | 10,799 |
| Meshtastic LongFast | 36 | 73.82% | 0.25% | 46.55% | 20.48% | 26,106 |

The four busiest towns offer 1,200, 1,140, 960 and 720 DMs/h. The two smaller towns offer 420 and 360. Each upgraded town gets one access radio for 24 clients and one radio for its hilltop link. Each paired hilltop gets three radios. The 24 quiet sites retain one radio each. The fastest layout reached 94.23% local ten-second delivery in the four busiest towns and 50.38% across the divide. All 4,608 priority alarms arrived and one urgent DM lacked a receipt.

Each upgraded access radio runs nine groups of eight assigned positions every ten seconds. Each client has three opportunities. The schedule retains sensor positions and repeats the grant. Ordinary receipts use assigned uplinks. The paired feeder gets three or nine exchanges, and each backbone link gets two or four. Short shared feeder exchanges rotate among the other children. Neighbor rescue listening is disabled when either partner runs the new calendar. The comparison therefore includes changes to feeder service and available diversity. Independent PPS, 30 ms guards and local Wi-Fi between boards are assumed. Between-site links use LoRa exclusively. Simultaneous links require enough isolation and channel separation. The 36-site model does not certify RF coexistence.

## Counting messages and transmission time

Each conversation plans six messages and closes one hour after its first message. A late or missed delivery can prevent later replies. The denominator retains them. Elapsed delivery starts at message generation. Confirmed means an endpoint receipt made it back by close. Group reach counts each subscriber once per post. Routine collection counts readings received by the end of the simulated run.

Eight paired seeds supply the regional comparison. Each four-hour trial scores traffic from the middle two hours, allowing an hour on either side. Airtime uses all four hours, including background work, retries, control, data and forwarding. The regional study adds the QK timing transmission once per site (17.024 seconds per hour). Backhaul status is a subset of feeder and backbone airtime. The busiest radio is the highest four-hour mean for any infrastructure board across the seeds. Total TX sums client and infrastructure radio-seconds across all channels. It excludes idle listening, guards, Wi-Fi and unmodeled traffic. It cannot determine channel occupancy, regulatory compliance or field performance. The studies leave frozen v1 unchanged.
