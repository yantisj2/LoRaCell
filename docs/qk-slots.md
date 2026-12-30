# Spending compact grant time on TDMA service

Offline simulation · Jonathan Yantis · MIT · Generated data CC BY 4.0

**Use the predictable grant gap for longer weak-client recovery packets. Change how clients compete for the existing chat positions.** In the dense scenario, 76.33% of weak readings reached the core before the next reading, up from 65.44%. In the crowded venue, 62.23% of private offers reached the recipient within ten seconds, up from 47.84%. Most of the chat improvement came from scheduling and retry behavior. Extra open slots alone reached 51.15%.

The [simulator](../tools/qk_slots.py) keeps the [signed 60-second schedule and four custody ACK opportunities](qk-control.md). Its baseline is the previous quiet policy with the original full-length reservations. All variants use a current signed grant every ten seconds. A missed grant never authorizes a timed transmission. A missing layout requires a full refresh. All results concern first reception. This study adds no endpoint receipts.

## How much time can be scheduled?

A branch serializes three grants. To keep all cells on the same layout, reserve each role's maximum length, including all four beats of private selectors. The shorter shape follows a predetermined cadence. A branch needing a different plan must coordinate the change before using it. An unscheduled long grant cannot displace a live data slot.

| Role | Full bytes | Compact maximum bytes | Full RF ms | Compact maximum RF ms |
|---|---:|---:|---:|---:|
| SR | 160 | 152 | 246.016 | 233.728 |
| MR | 128 | 111 | 203.008 | 178.432 |
| LR | 128 | 111 | 369.152 | 332.288 |

This guarantees **73.728 ms** on five beats per minute, or 22.1184 seconds per branch-hour. The previous layout also had 97.856 ms before its 9.700 s close limit. Together they allow 171.584 ms on compact beats. Site transmitter-seconds from the control experiment have a different denominator. Late relay payloads and status obligations still own all eight relay turns, including turns that ultimately remain silent.

The selected schedule, `focused`, splits the first primary position from each data row. A client assigned to the protected fallback already vacates this primary. Leave the owner in place whenever there is no vacancy. In a known vacancy, the first seat of the row nine beats earlier has exclusive access for a pending sensor backlog. Skip it for chat, feedback or a failed timing or grant check. Reserve up to four readings in 88 bytes. The 0 and 9 management phases never lend these positions.

| Beat type | Positions per hour per site | Recovery SF, SR / MR / LR | Added duration per branch | Close |
|---|---:|---|---:|---:|
| Data with full grants | 40 | 7 / 8 / 9 | 63.728 ms | 9.665872 s |
| Data with compact grants | 280 | 8 / 9 / 9 | 165.296 ms | 9.693712 s |
| Management with full grants | 20 | — | 0 | 9.602144 s |
| Management with compact grants | 20 | — | 0 | 9.528416 s |

These are potential positions. In the dense runs, 242,960 vacancies across 768 site-hours produced 44,418 actual recovery transmissions and 40,667 recovered readings at the first hop. Many readings would have been collected later. The net increase at the core was 4,952 readings, including 4,688 weak readings.

The comparison `fixed` already spends some old slack on SF7/8/9 recovery, keeps full grant reservations and uses identical chat and copy rules. Moving to `focused` spends another 101.568 ms on each compact data beat, using 73.728 ms of grant time and 27.840 ms more old slack. It raised timely weak delivery from 75.05% to 76.33% in dense sensing. The difference was positive in all eight dense populations. Weak delivery by cutoff rose from 93.59% to 93.91%, or 736 more readings. Both delivered exactly 16,269 venue offers in ten seconds. There is no consistent independent chat gain from packing the grants.

## Chat scheduling

- Send a fresh post in the first available window. Randomize retries across the three windows. After a failed SR open attempt, wait for the next beat and cap backoff at one beat for the first two failures and two beats after that. A later opportunity still requires a usable grant. No same-beat feedback is assumed.
- Keep the existing demand leases. In addition to the previous crowd detector, open all slots if more than nine distinct clients succeeded in the preceding twelve beats. Marginal or repeatedly unsuccessful contenders choose SF8. Others may choose any open position.
- A leased speaker can use the chat windows on its primary beat. Its ordinary or protected sensor position then carries readings only, using a separate center. Keep the previous blind leased replay and next-beat resolution.
- The `focused` variant adds a third private copy at SR after twelve beats for a recipient with estimated margin below 6 dB, when two copies have already been sent. It uses a normal downlink behind fresh traffic. No regional copy or backhaul ACK is added. The `direct` variant omits this additional SR copy.

The [two-downstream relay plan](qk-conversations.md) remains intact. All towers have independent PPS. The two-radio extensions use an 8,000 application B/s BLE interlink with 28 ms per 224-byte transfer. The builder checks staging and 100 ms IP transit on both paths. Grant guards remain 90 ms, data guards 30 ms, and the modeled burst limit 400 ms. The tightest close leaves 6.288 ms before the plan limit and 306.288 ms before the next beat. The channel fixture excludes adjacent beats. This is a logical schedule check only.

## Results

The sweep produced 320 distinct four-hour trials including exploratory variants, or 1,280 simulated network-hours. Each row below compares eight paired populations of 24 sites and 1,728 clients. Every venue cohort contains 19,198 offered private messages over 16 surge hours. The four regular speakers include some peers served in neighboring cells. The forced cross-cell variant sends every venue message across four LoRa relays and the IP core. There is no added link gain. All weak clients miss the indicated number of consecutive grants every half-hour. Natural losses continue on clear beats.

| Workload and missed grants | By 10 s, base → focused | Extra by 10 s | p95 seconds | Undelivered at cutoff |
|---|---:|---:|---:|---:|
| Four speakers, 3 | 82.96% → 85.34% | 457 | 28.24 → 23.76 | 8 → 9 |
| 128 possible speakers, 3 | 47.84% → 62.23% | 2,763 | 69.51 → 44.45 | 13 → 23 |
| Dense sensors, 6 | 82.97% → 84.74% | 340 | 28.32 → 25.28 | 32 → 17 |
| Dense sensors, 0 | 83.26% → 85.74% | 476 | 26.68 → 22.61 | 4 → 12 |
| Forced four-hop path, 3 | 41.19% → 43.27% | 400 | 47.65 → 45.34 | 4 → 0 |

The p95 values pool first receptions. Deadline percentages include all offers. In the crowded scenario every population gained 10.64–16.37 percentage points by ten seconds. In dense sensing seven of eight improved, with changes from −0.33 to +3.87 points. Small differences in eventual delivery varied by population. Fades and group transmissions are shared, and a changed data schedule changes the order of random packet losses. No claim of equal eventual reliability follows from these runs.

| Policy | Crowded venue by 10 s | Dense venue by 10 s | Dense weak readings by 180 s | Dense site TX, s/h |
|---|---:|---:|---:|---:|
| Original quiet schedule, base | 47.84% | 82.97% | 65.44% | 204.62 |
| Two extra open slots when compact, chat | 51.15% | 83.05% | 65.46% | 204.70 |
| Chat rules alone, pace | 62.92% | 84.55% | 65.42% | 204.57 |
| Chat rules and stronger recovery, direct | 62.52% | 84.47% | 76.46% | 204.68 |
| Plus selective SR copy, focused | 62.23% | 84.74% | 76.33% | 205.19 |
| Same copy and chat rules, old slack only, fixed | 62.52% | 84.74% | 75.05% | 205.12 |

The chat-only expansion adds one 112-byte SF7 position in the middle window on all beats and a 72-byte position in the first window on compact beats. This makes 660 extra open positions per SR cell-hour. In the crowded runs, 126,720 additional positions attracted 8,997 attempts and 6,234 successful posts. Attempts include collisions, and successful uploads can displace later attempts. Under the revised contention policy the extra raw positions had little marginal value. A four-seed test that simply advanced access without spreading retries raised crowded p95 from 69.70 s to 99.65 s.

For six missed grants, the network delivered 219,445/233,680 weak readings with focused recovery, up from 214,757. Weak private reception within ten seconds rose from 47.91% to 50.21% of 20,121 offers, eventual reception from 96.71% to 96.99% and weak regional reception from 97.69% to 97.87%. In the crowded scenario weak private reception within ten seconds rose from 44.27% to 48.40% while eventual delivery went from 97.27% to 97.23%. A broader copy rule for estimated margins below 10 dB across all roles (`strong`) raised the dense site bill to 208.92 s/h and p95 to 31.00 s.

Site TX excludes QK, BLE and clients. In dense sensing, client TX aggregated per site-hour went from 63.74 to 67.69 s. The busiest rolling site hour across the five focused workloads reached 518.04 s of the modeled 1,800 s budget. See [idle listening and paging](qk-idle.md) for individual receiver costs. The control simulation models current authorization and lossy relay custody. It assumes sensor backlog knowledge after successful upload, treats a pending chat queue as busy for recovery, and does not model a complete feedback codec or hardware timing. No firmware, power or RF behavior was qualified.

## Reproduce

Python 3 from the repository root. Use a separate new directory with `--save` to retain individual trials and `--read` to recompute their summary. The first five runs reproduce the principal comparisons. The other settings were exploratory.

```bash
seeds=(1710 1711 83171 83172 1953 2492 3781 9440)
main=(base chat pace fixed focused direct prior protect strong)
python3 -B tools/qk_slots.py dense --burst 6 --plans "${main[@]}" --seeds "${seeds[@]}"
python3 -B tools/qk_slots.py wide --burst 3 --plans "${main[@]}" --seeds "${seeds[@]}"
python3 -B tools/qk_slots.py hot --burst 3 --plans base fixed focused direct prior protect strong --seeds "${seeds[@]}"
python3 -B tools/qk_slots.py cross --burst 3 --plans base focused --seeds "${seeds[@]}"
python3 -B tools/qk_slots.py dense --burst 0 --plans base focused --seeds "${seeds[@]}"
python3 -B tools/qk_slots.py dense --burst 6 --plans vacant repair mix flow spread steady safe busy balance
python3 -B tools/qk_slots.py wide --burst 3 --plans tail short early flow spread steady safe busy balance
python3 -B tools/qk_slots.py dense --burst 0 --plans protect strong
python3 -B tools/qk_slots.py cross --burst 3 --plans protect strong
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
```
