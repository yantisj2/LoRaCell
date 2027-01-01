# What public radio observations tell us about roaming

Reviewed 30 December 2026. **Test short overlaps, interruptions and asymmetric replies.** The public MeshCore drives below establish that those possibilities deserve attention. I found no representative sample of how often ordinary clients cross a serving boundary, how long both sites remain usable, or how often a handoff succeeds. None of these observations directly measures LoRaCell admission or DM confirmation.

## MeshCore in motion

- [German MeshMapper field report, 15 December 2026](https://www.kernel-error.de/2026/12/15/lora-mesh-meshcore-teil-5-wardriving-meshmapper/). Two partly overlapping drives recorded 111 and 116 hybrid pings with different antenna placements. Neither produced a green map square, though discovery sometimes worked and an observer system recorded three TX probes from the second drive. A later urban drive saw replies from two repeaters to one TX probe amid missed responses. The app alternated discovery and flood probes and could defer flood probes in recently covered squares. Dividing three by 116 would mix probe types and mistake observer visibility for success. The report gives no duration for joint reachability.
- [South Carolina rover test](https://brokensignal.tv/pages/meshcore_range_test_3_repeaters_50_feet_up.html). A roof antenna probed three co-located repeaters at about 50 ft, one at a time, with zero-hop requests. All stopped answering at 1.6 miles before one returned. All answered at 1.8 miles on another stretch. Reach varied from under a mile through trees to roughly four miles along a clear path. Sequential probes sampled different locations. The report lacks attempt counts and cannot measure overlap between separate sites. Its suggested one-mile spacing is a planning opinion.

## Path variability and observation bias

[MeshRank’s 10–11 December snapshot](https://meshrank.net/multibyte-routing.html) counted 401,527 validated paths for 32,000 stored message IDs after excluding 194 without a valid positive path. At least one path exceeded 21 hops for 2,091 IDs (6.53%). Only 1,074 IDs had exact RF receipts. Older summaries for the rest can merge messages and lose variants. A single flood can produce many paths while a sender stays still. These counts tell us neither the number of people moving nor the path taken by a typical direct message. Unheard sends are missing.

[MeshMapper’s collection method](https://wiki.meshmapper.net/app_how_it_works/) and [access conditions](https://wiki.meshmapper.net/faq/) matter for replication. Public maps pool observations. Programmatic access requires a provisioned key. The MeshCore review used published aggregate observations only.

## Comparable field data for stress tests

- [Kousias et al., Table 1](https://medialibrary.uantwerpen.be/oldcontent/personalpage52076/files/lora.pdf#page=2). Fifteen Antwerp postal-truck devices sent every 30 seconds. Of 103,236 received LoRaWAN messages, 83,094 fell below 4.31 km/h, 10,586 in the next band through 11.42 and 9,556 in the upper band through 32.02. Speeds came from displacement over elapsed time. Four radios supplied over half the sample. Stops, turns and missed receptions limit transfer to other users.
- [Vehicular LoRaWAN field tests, §§5–6](https://www.mdpi.com/1424-8220/24/6/1801). On a straight road at 50, 70, 90 and 110 km/h, most settings achieved 90–100% packet reception and some 84–88%. Packet counts varied with speed. The experiment used 10-byte payloads, 125 kHz and SF7–12. Use 0%, 5% and 15% as illustrative access loss levels. Speed alone does not establish outage probability.
- [Marcelis et al., DaRe, §§4–5](https://pure.tudelft.nl/ws/portalfiles/portal/112888934/DaRe_Data_Recovery_Through_Application_Layer_Coding_for_LoRaWAN.pdf#page=9). Roughly 5,000 mobile frames combined 300 km by bicycle at 22 km/h and 350 km by car at about 80 km/h on flat terrain. The car fit switches good to bad with probability 0.25 and bad to good with 0.21 per 15-second sample. Loss is zero when good and 0.85 when bad. This implies 54.35% bad occupancy, 46.20% marginal loss and a mean bad spell of 71.4 seconds. These are fitted channel properties, not durations of lost service.

## Converting distance to a test schedule

Assume 1,000 m between successive boundaries and 100 m of joint coverage. Seconds equal 3.6 times metres divided by km/h. The distances are adjustable assumptions. Entries describe motion without stops.

| Speed (km/h) | Seconds between boundaries | Seconds in overlap |
|---:|---:|---:|
| 4 | 900 | 90 |
| 10 | 360 | 36 |
| 22 | 163.6 | 16.4 |
| 30 | 120 | 12 |
| 50 | 72 | 7.2 |
| 80 | 45 | 4.5 |
| 90 | 40 | 4 |

Repeat with touching coverage and a 100 m gap lasting the same time as the listed overlap. At 80 km/h, a 1.6 km spacing with 160 m overlap gives 72 and 7.2 seconds. Compare dispersed arrivals with a group crossing together at fixed total traffic. Report failed admissions, time without service and confirmations before the next crossing as well as eventual receipts.

For the severe car case compare independent 46.20% losses against the fitted process at equal marginal loss. Initialize bad with probability 0.25/0.46. Advance on elapsed 15-second ticks, including idle periods. Holding state between samples is an assumption. Apply to mobile access only, replacing comparable baseline loss. Shared fading across sites and loss on the return leg are separate sensitivity tests. LoRaWAN uplinks cannot calibrate either directly.

To estimate a local distribution, ask consenting drive-test teams for aggregate counts by speed band, route type and antenna placement. Log scheduled attempts including misses, distinguish discovery from two-way success, and report run lengths with zero, one and multiple usable sites. Keep gaps in recording separate from measured silence. Count trips and retain censored intervals at trip ends. Omit identifiers, coordinates and exact timestamps from shared results.
