# Cell airtime and recipient reliability

Offline experiment · Jonathan Yantis · MIT

**The timing budget belongs to the carrier.** The SK-C2 airtime comparison accompanying QK, under “Where the gain comes from”, specifies 18 charged seconds across 3,660 seconds. Its cadence models add 10 ms per timing transmission. QK's 367-packet bound is 17.385984 s RF and 21.055984 s with that reserve. The separate 30 s combined ceiling in an earlier simulation was an assumption. Neither figure gates the cell simulations here.

For US 902–928 MHz, [47 CFR §15.247(a), (b), (e) and (f)](https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15/subpart-C/subject-group-ECFR2f2e5828339709e/section-15.247) distinguishes frequency hopping, digital modulation and hybrids. For example, a qualifying frequency hopper with 250–500 kHz measured 20 dB bandwidth needs at least 25 frequencies with average occupancy per frequency limited to 0.4 s in 10 s. The digital modulation route has a 500 kHz minimum measured 6 dB bandwidth and separate power and spectral density rules. There is no general 18 s/hour aggregate limit in this rule. Verify the actual classification, grant, spacing, individual channel reuse, interference and site limits including timing traffic. Splitting simulation accounts does not split regulatory obligations.

## Compare the original frames

Run from the repository root with Python 3.9+. The [scenario runner](../tools/qk_scenarios.py) accepts one value or a comma-separated list in seconds of tower cell TX per rolling 3,600 s. Exclude QK, other radios and client transmissions from this budget. Default to RF duration alone for a sweep. Add a per-transmission reserve if needed. Without a budget the previous per-epoch presets and 10 ms reserve remain available.

```sh
python3 -B tools/qk_scenarios.py --plan sensor --workload sensor --cell-budget-s 2,3,4,5,6,8,18 --hours 24 --trials 12
python3 -B tools/qk_scenarios.py --plan message --workload message --cell-budget-s 3,4,5,6,8 --hours 24 --trials 12
python3 -B tools/qk_scenarios.py --plan message --workload message --cell-budget-s 3,4,5,6,8 --reserve-ms 10 --allocation even
```

Any rolling hour can touch 21 epochs. Reserve the entire base page for all 21. Each tower tracks actual optional charges in the current and previous 20 epochs. This conservative count includes whole groups at both boundaries. The default rolling policy can spend remaining credit immediately. The even policy caps each epoch at 1/21 of the optional balance originally available for the window. An explicit `--down-ms` also caps each epoch. Report a page shortfall instead of simulating an operational network below the control floor.

The sensor page costs 107.648 ms RF and the message page 101.504 ms. This reserves 2.261 and 2.132 s per rolling hour. Receipt pages, grants, additional page bytes for multicast, data downlinks and reverse delivery all share that tower's account. The timing carrier separately averages 17.024 s RF/hour.

| Cell budget | Sensor plan private delivery / proof | Sensor feed by next update | Message plan private delivery / proof |
|---:|---:|---:|---:|
| 2 s | Page shortfall | — | Page shortfall |
| 3 s | 42.54 / 14.04% | 47.51% | 43.75 / 19.85% |
| 4 s | 80.35 / 58.22% | 93.47% | 92.30 / 76.56% |
| 5 s | 99.51 / 98.63% | 98.38% | 99.41 / 98.25% |
| 6–18 s | 99.51 / 98.63% | 98.38% | 99.40 / 98.42% |

These are the [original workloads](qk-scenarios.md#compare-frame-designs), including 320 readings and five private offers/hour on sensor, 40 readings and 40 private offers/hour on message, 10% recipient proof and two grant offers/hour. Seed 1710, 576 tower-hours per case. Receipt percentages use every request, including unfinished work. Sensor uplink custody stayed at 99.91% whenever the pages fit. Those clients were already admitted. With only 3 s the sensor simulation still had seven grants pending. At 5 s, charging 10 ms extra per packet reduced proof returns to 95.21% on sensor and 89.61% on message. Treat reserves as explicit test variables.

## Reliability across three towers

This is the original all-IP comparison. For [mixed IP hubs and two-radio BLE extensions](qk-regions.md), use the regional experiment. It adds in-band queues, explicit route costs and a different default simulation allowance.

The [inter-cell model](../tools/qk_scale.py) measures a stricter four-leg exchange. A device uploads a 16 B message, a second tower delivers it, the recipient uploads an endpoint-authenticated receipt and the originating tower returns it. Only that last verified arrival counts as proof. The model assumes authenticated processing succeeds on intact packets. Crypto behavior is tested separately. Every site has independent PPS and uncongested IP. No tower derives time from another.

- Each of three towers has 64 active SF7-capable clients and one half-duplex radio. Every transaction crosses a cell boundary. Uniform arrival rates are per tower. A 10% hotspot redirects 10% of traffic to one seat per destination tower. There are no parked clients, multicast or sensor samples competing in this dedicated message test.
- The five-position reference has 64 regular uplinks and five downlink positions per epoch. The rows variant has 64 of each. The dense variant has 128 uplink opportunities and 80 addressed downlink positions. Each of 16 rows gives each tower eight uplinks and five downlinks of 140 ms plus two 260 ms rotating fallback positions. Offset the three phases within the row, using 7.02 of 7.6 s total. Give each client two distinct primary positions. The two fallback positions reserve space only. Their behavior under correlated fading is a separate study.
- The dense 200 B page budgets 16 B control, 16 B lane map, 8 B parked map, 80 one-byte selectors, 64 B signature and 16 B tag. A selector uses a six-bit local seat and two mode bits. Charge 169.088 ms at SF8. Stagger the control windows independently of the RF data phases. Actual co-site and neighboring interference require measurement.
- The dense message slot holds up to 88 B total. An encrypted 40 B inner object and 24 B receipt can share one 24 B link envelope. With `--pack-proofs`, a client without data can send two independent 24 B proofs together. One terminal echo fits the control header. No receipt chain follows. A job can be delivered once and still be missing its proof.
- Each client receives the signed page with probability 95% per epoch. The two radio directions have independent 10% uplink and 6% downlink loss in addition. Lost pages suppress that client's scheduled traffic. A downlink is tried at most three times. Both private legs wait at least one epoch before forwarding. Retries in the main table are two epochs apart. Jobs expire at ten epochs. Up to four source jobs wait per seat. Reply and tower queues use time expiry without a modeled RAM ceiling. Throughput excludes unfinished and expired transactions. No drain. Per-epoch packet transmission and loss are simulated. PPS acquisition, channel-specific errors, control verification cost and tower failures are outside this model.

### Measured in the model

Seed 1710, four 24-hour trials of three towers, 288 tower-hours per case. The check seed is 83171. Each message requests a receipt. RF budgets exclude a packet reserve. Rates are averages across the three sites. P95 uses successful returns and the 180 s epoch grid. The primary comparison for 500 offers/hour leaves the two-proof option off.

| Cell RF budget / hour | Data received | Proof returned | Verified messages / tower-hour | Mean cell RF / hour |
|---:|---:|---:|---:|---:|
| 12 s | 36.37% | 3.83% | 19.1 | 11.47 s |
| 18 s | 50.81% | 17.16% | 85.7 | 17.22 s |
| 24 s | 66.49% | 29.98% | 149.7 | 22.97 s |
| 36 s | 90.14% | 61.12% | 305.1 | 34.29 s |
| 45 s | 97.70% | 83.77% | 418.2 | 41.17 s |
| 54 s | 99.50% | 98.73% | 492.9 | 45.23 s |
| 60 or 72 s | 99.50% | 98.73% | 492.9 | 45.23 s |

**Use 500/hour as a stress point, with margin at lower loads.** A rolling budget of 18 s supported 160 offers/hour at 98.45% proof, and 36 s supported 360/hour at 98.41%. With 54 s and 500 offers/hour, doubling the three loss inputs reduced proof to 81.97%. Adding a 10 ms packet reserve reduced it to 77.41%. With only 10% requesting receipts, 800 offers/hour achieved 99.21% delivery and 98.30% proof among requests. These are separate offered loads, not guaranteed admission limits.

With packed proofs enabled at 500 confirmed offers/hour, **143,082 of 143,782 reached the destination, and 142,011 returned proof**. Of those delivered, 1,071 (0.75%) lacked a returned receipt at cutoff. Another 700 did not reach the destination. Successful proof P95 was 18 minutes. The mean tower cell RF time was 44.62 s out of 54, with a 52.98 s conservative rolling peak. Client uplinks consumed a separate aggregate 36.61 s per tower-hour. The check seed delivered 99.52% and returned 98.73% proof.

A busy destination matters. With the 10% hotspot, packing two proofs raised successful return from 89.54% to 98.01% in the primary run and from 89.53% to 98.02% in the check run. A single continuously busy client still has only 40 scheduled primary opportunities per hour before losses. Bound queues and admit by destination as well as tower.

The original five downlink positions can issue only 100 private transmissions per tower-hour. A completed inter-cell transaction uses two of them across the network, limiting the average to 50 verified transactions per tower-hour even without loss. Dense with packed proofs reached 542.5 verified transactions per tower-hour at 550 offered and a 54 s ceiling. That exceeds ten times the earlier frame's theoretical ceiling by spending more RF time and using a dedicated message profile. This does not establish a tenfold advantage over any other network.

### External context

[Meshtastic's indoor relay study](https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/cmu2.70221) observed 397/400 destination deliveries through its best placed relay on a short one-second-interval workload. The [rural trial](https://www.mdpi.com/2079-9292/15/23/5445) achieved 271/345 with one repeater and 321/345 with two at nominal one-minute cadence. Those figures count direct and forwarded successes together. Neither measures sustained per-repeater returns verified by the sender.

A [MeshCore community simulation](https://github.com/meshcore-dev/MeshCore/issues/1342) reported 66% acknowledged completion in one test and 95% for an experimental variant over 200 DMs. It does not give a comparable, sustained field rate. The [Sofia observer](https://labs.ripe.net/author/fernandodpr/a-meshtasticmeshcore-bridge-at-ripe-93-what-i-built-what-it-measured-and-what-it-didnt/) counted 118–147 packets/hour. They may include control and relay copies. The [Aspen test](https://ve6slp.ca/projects/meshcore/load/) counted correct bot answers. External volumes supply stress inputs only. With 147, 360 and 1,080 QK offers/hour per tower and all requesting proof, the packed model returned 98.91%, 98.90% and 23.28% respectively. These are synthetic workloads.

A fair field comparison needs the same endpoints, signal conditions, data size, deadline and offered traffic. Log original IDs at the source, destination and sender's receipt handler. Count each unique ID once, identify actual relay involvement and separately report missing forward, missing return, duplicate and late events. Include single weak endpoints as well as distributed traffic.

```sh
python3 -B tools/qk_scale.py --backhaul ip --mode dense --rates 500 --cell-budget-s 12,18,24,36,45,54,60,72 --receipts 1 --retry 2 --hours 24 --trials 4
python3 -B tools/qk_scale.py --backhaul ip --mode dense --rates 500,550 --cell-budget-s 54 --receipts 1 --retry 2 --pack-proofs --hours 24 --trials 4
python3 -B tools/qk_scale.py --backhaul ip --mode dense --rates 500 --cell-budget-s 54 --receipts 1 --retry 2 --pack-proofs --hot .1 --hours 24 --trials 4
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
```

Use `--seed 83171` for the second run and `--json` for denominators. All results are simulation only. No firmware or hardware acceptance. Original model outputs and derived data are CC BY 4.0, Jonathan Yantis.
