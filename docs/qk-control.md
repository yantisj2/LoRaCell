# Compact tower grants and relay silence

Offline simulation · Jonathan Yantis · MIT · Generated CSV and JSON data CC BY 4.0

**Use a full signed schedule every six beats, a self-contained signed snapshot on the five intervening beats and four return opportunities for custody before suppressing idle status.** This recovered 7.4–9.1% of site TX in the two principal stress workloads with unchanged delivery and recovery measures.

The [TDMA follow-up](qk-slots.md) spends the predictable grant savings. The [client study](qk-idle.md) estimates listening time and the delay of reaching a sleeping device.

## Results

The study ran 196 four-hour trials, or 784 network-hours including alternatives and repeated controls. Each principal row below uses eight paired populations. The reference and quiet runs have identical delivery metrics, venue first-reception times, weak-client recovery samples and coverage counts for each matched seed. This equality held in all 28 reference–quiet pairs including the four-seed no-burst controls and the 15% loss stress. It is a result under the model, not a field guarantee.

| Workload and consecutive missed grants | Full control site TX | Quiet site TX | Grant saving | Relay saving | Total recovered |
|---|---:|---:|---:|---:|---:|
| Dense sensors, six misses | 220.99 | 204.62 | 15.69 | 0.68 | **16.37 s/h (7.41%)** |
| Ordinary sensors, three misses | 197.05 | 179.02 | 15.69 | 2.33 | **18.02 s/h (9.15%)** |

All figures are seconds per site-hour averaged across 24 sites, including both LoRa radios at extensions and excluding client, BLE and QK carrier airtime. Site TX includes traffic and control. Across the network this saves 393–433 transmitter-seconds per hour. Simultaneous use across sites prevents interpreting this as one continuous interval. Dense sensing leaves less idle relay time. Quiet removed 15,798 empty RF transmissions over 32 dense network-hours and 51,432 over 32 ordinary network-hours.

| Policy | Dense recovered s/h | Ordinary recovered s/h | Duplicate parcels, dense / ordinary |
|---|---:|---:|---:|
| Full grants and status | 0 | 0 | 0 / 0 |
| Quiet after four | 16.37 | 18.02 | 0 / 0 |
| Echo after two | 17.17 | 20.61 | 4 / 17 |
| Immediate ACK then silence | 18.90 | 24.04 | 37 / 252 |
| Batch by second turn | 22.27 | 25.99 | 156 / 428 |

At 15% trunk erasure with six missed grants, reference, quiet and batch generated 32, 33 and 778 duplicate parcels over 16 network-hours each. These are redundant relay decodes, filtered before onward delivery. Batch lost 0.26 percentage points of weak private delivery against the matched reference. Quiet preserved the measured delivery rates. Both reference and quiet ended that stress test with 12 accepted parcels awaiting ACK and 40 outstanding without a recorded decode. None is credited as confirmed custody.

### Recovery

Each main workload had 23,368 weak-client outage episodes. Delay is **additional time from the first unblocked beat**. It excludes the forced blackout. RX requires a usable current grant, TX also requires QK eligibility. This measures permission to use a turn, not message latency.

| Policy and workload | RX on first clear beat | TX on first clear beat | RX p95 | TX p95 | TX p99 | No TX recovery observed |
|---|---:|---:|---:|---:|---:|---:|
| Reference or quiet, dense, six misses | 89.19% | 83.36% | 10 s | 40 s | 480 s | 60 |
| Reference or quiet, ordinary, three misses | 88.95% | 83.25% | 10 s | 50 s | 480 s | 58 |

Unresolved episodes count in percentile denominators and end at the next forced outage or observation cutoff. No weak-client transmission was allowed from missed or stale control. The dense comparison delivered 96.71% of 20,121 weak private offers, 97.69% of 196,230 weak regional listener copies and 91.90% of 233,680 weak readings in both policies. The six losses still hurt service. On the four original seeds, dense reference weak private delivery dropped from 97.67% with no forced loss to 97.01% with six misses and 95.21% with twelve.

A preceding-grant dependency was costly. In the four-seed ordinary three-miss case, chaining increased TX recovery p95 from 50 to 150 s and cut weak private delivery from 97.60% to 91.03%. Each further natural grant loss can invalidate the chain again.

| Full schedule cadence | Grant TX, s/site-hour | After losing layout and missing a full refresh, RX p95 | TX p95 |
|---|---:|---:|---:|
| 10 s | 91.91 | — | — |
| 30 s | 79.35 | 50 s | 80 s |
| 60 s | 76.22 | 110 s | 130 s |
| 90 s | 75.17 | — | — |
| 180 s | 74.12 | 350 s | 350 s |
| 360 s | 73.60 | — | — |

Grant TX prices use the same dense eight-seed packet histories. Reload times are separate ordinary-sensing four-seed runs with one forced loss at a full refresh, 11,768 episodes each. Dashes indicate untested recovery intervals. A 30 s full schedule costs about 3.14 s/site-hour more than 60 s. Use that shorter cadence as a candidate during churn. Extending 60 s to 180 s saves only 2.09 s/site-hour while tripling the cold recovery delay.

## Control design

Use the [two-downstream layout](qk-conversations.md) with 10 s beats, 30 ms data guards and 90 ms grant guards. Keep full signed schedules at least once per minute in stable service. Between them send a **signed current snapshot** every beat. Make its changing fields complete for the current beat. A client can miss several updates and use the next one if the stored layout, admission and context still match. The simulator gives no credit for skipping a current grant.

- Full SR/MR/LR grants use 160/128/128 B at SF9/9/10. A compact grant budgets the same 64 B [Ed25519 signature](https://www.rfc-editor.org/rfc/rfc8032.html#section-5.1.6) and 16 B [AEAD tag](https://www.rfc-editor.org/rfc/rfc8439.html#section-2.8). Group members possess group keys. Preserve tower-only authority for schedules and feedback. See the [QK security assumptions](qk-cell.md).
- Allow 16 B for current control, including the plan reference, flags, previous uplink success bitmap and three group cursors. Carry six lease IDs at SR or one at MR/LR, two bytes of counts and one short ID per private downlink selector in the previous four beats, including copies. This gives **104–152 B at SR** and **99–111 B at MR/LR**. These are size budgets. The IDs rely on stable admitted bindings and the last verified complete layout. Scope signature verification to tower, boot, generation, absolute beat and direction. A matching compact grant cannot extend credentials or change ownership. Use a full grant on change or if an encoding needs more space. Fail closed if the full encoding is insufficient.
- Every timed TX still requires a current authenticated grant, a valid admission and the existing timing gate. Missing controls grant no permission. An admitted client may listen after decoding a valid current grant even if its timing is insufficient for TX. A lost layout requires a verified full schedule. A changed trust or serving context requires fresh admission. Do not interpret absent feedback as success. Keep durable delivery state separate.
- Unchanged frequency, SF, propagation model, control error and packet positions isolate the accounting benefit. Charge actual packet length but keep the full-length control reservations. The saved time is **RF transmitter time**. It does not create new slots in this comparison.

## Backhaul

Use 8,000 application B/s for each close BLE interlink, reserving 28 ms for each 224 B transfer. Two LoRa parcels per direction per beat still fit. Each parcel piggybacks 24 B of protected link status, including a budget for sequence and selective acknowledgment state. There are at most eight unconfirmed parcels per directed link. Forward on first successful receipt, retain the sender's copy until positive custody feedback and suppress duplicates at the receiver. A duplicate renews the need for an ACK. Retry after 20 s without confirmation, subject to staging and available turns. Count an independent potential RF erasure on every opportunity, even a suppressed one, to pair the loss traces.

Keep the RF positions reserved so either direction can resume. No payload ever waits for a heartbeat. Silence is allowed only after any due status. Transmit a heartbeat on the first opportunity after six beats without an outgoing packet. The simulator keeps routes stable and does not treat silence as a route failure. A lost ACK can still cause a retransmission. No per-listener receipt or per-reading endpoint ACK is added.

| Policy | Behavior on a turn without payload |
|---|---|
| reference | Full grant every beat and status every relay turn |
| signed | Compact snapshots between full schedules, status every turn |
| quiet | Cover four reverse opportunities after new custody, counting piggybacks, then silence |
| echo | Cover two reverse opportunities, then silence |
| ack | Send status on the next reverse opportunity, then silence |
| batch | Piggyback when possible, otherwise wait until the second reverse turn of the beat |
| chain | Same relay timing as ack, but each compact grant requires the preceding grant |
| reload | Same relay timing as ack, with the stored layout erased at each forced outage |

## Tests and scope

The [simulator](../tools/qk_control.py) replays the 24 sites and 1,728 clients on the same synthetic terrain with no added dB. Dense sensing produces one reading per client every three minutes. Ordinary sensing uses the variable traffic profile with a four-speaker venue surge. Each trial spans hours 17–21. Timing and grant reception are sampled for every weak client on every beat, including silent periods. In each nonzero burst test all weak clients simultaneously miss the stated number of consecutive grants every half-hour, starting 15 minutes into the run, including a scheduled full refresh. Natural shadowing, frequency notches, residual losses and the QK timing gate continue throughout.

The reference here replaces the earlier implicit reliable relay return with lossy explicit custody. Use matched controls from this study. The model assumes prior admission and stable layouts, checks control eligibility and prices signed formats. It does not implement a wire codec, signature execution, durable reboot state, sensor receipt-page loss, complete access ACK retransmission exchanges, route discovery, BLE reconnection, receiver battery costs or calibrated packet-size error curves. Weak clients are assumed awake for the recovery checks. A missed grant can outlast the four-beat private history. The experiment measures first reception and control recovery, not verified application delivery or clock qualification. No firmware or hardware was operated.

## Reproduce

Run from the repository root in Bash or Zsh with Python 3. The first two commands use all eight seeds. The other runs use the first four by default. To retain per-seed JSON, add `--save` with a new output directory. Use `--read` with the same options to regenerate the summary from those records. The columns `grant_every_N` reprice the same private-selector history at intervals of N beats.

```bash
seeds=(1710 1711 83171 83172 1953 2492 3781 9440)
policies=(reference quiet echo ack batch)
python3 -B tools/qk_control.py dense --bursts 6 --policies "${policies[@]}" --seeds "${seeds[@]}"
python3 -B tools/qk_control.py hot --bursts 3 --policies "${policies[@]}" --seeds "${seeds[@]}"
python3 -B tools/qk_control.py dense --bursts 0 --policies reference signed quiet echo ack batch
python3 -B tools/qk_control.py hot --bursts 0 --policies reference signed quiet echo ack batch chain
python3 -B tools/qk_control.py dense --bursts 6 --policies signed chain
python3 -B tools/qk_control.py hot --bursts 3 --policies signed chain
python3 -B tools/qk_control.py dense --bursts 3 12 --policies reference batch
python3 -B tools/qk_control.py dense --bursts 6 --loss .15 --policies "${policies[@]}"
for n in 3 6 18; do
    python3 -B tools/qk_control.py hot --policies reload --period "$n" --bursts 1
done
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
```
