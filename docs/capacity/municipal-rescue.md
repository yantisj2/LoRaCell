# Recovering municipal sensor alerts

[Run data](municipal-rescue.csv) · [Simulator](../../tools/loracell_municipal_rescue.py) · [Baseline and topology](qos-peering.md) · [Tests](../../tools/test_loracell_municipal_rescue.py)

**All 24 original runs passed the 99.9% confirmation target with the shared SF10
pool and a neighboring tower.** The original failure was a sensor that could
never acquire a transmit opportunity. Adding more retries at the border would
have had no effect. The smallest change for this case is `quiet`. For a broader
municipal trial, test `reclaim`. Both are opt-in simulator experiments.

## What happened at cell 19

In the sensor workload, seed 61330, synthetic sender 2184 generated an alarm
4,091.644 seconds into scoring. Its estimated service margin was −18.39 dB.
It missed regular timing and all 17 SF10 maps it could still use. The last
frame began too late for another complete map. It transmitted zero copies.
Neither dispatch desk could receive the alarm.

After four consecutive map misses for the same alarm with no prior SF10
attempt, the client alternates between its partner and home on existing SF10 map occasions.
It selects **one** frequency before reception. A gap, a new alarm or a decode
resets the counter. Both sites must already send maps, use distinct centers
and have reciprocal, scheduled coverage. Only the preauthorized home pool
is eligible. The sensor cannot roam, extend a deadline or obtain a new
identity by hearing another tower.

| Recovered incident | Seconds since generation |
|---|---:|
| Cell 18 forwarded a copy that reached cell 19 | 141.369 |
| District collection | 150.772 |
| Ready at the exporting border | 153.725 |
| Direct desk received | 158.682 |
| Transit desk received | 160.482 |
| Both application receipts returned to the origin border | 167.747 |

The fifth partner listen decoded a map at frame 6902. The sensor sent the
three scheduled 64-byte copies. Home never decoded the uplink directly.
The peer's 80-byte relay consumed scheduled capacity and retained the
original expiry. The home tower deduplicates before export. Receipts go to
the originating application at the border. They do not go back to the sensor.

## What else broke

The [municipal ring](qos-peering.md) has 24 sites, 28 native radios, separate
peering radios, five-second service and ten-second authorization. Each run
scores two hours between an hour of warm-up and an hour of drain. A–B fails
for 15 minutes with 30 seconds of convergence. Only approved priority
traffic and its proofs can take the detour. Every run includes 384 alarms,
each with a direct and a transit desk. **One missing receipt out of 768
fails a run.** All deadlines start at the original alarm.

| Workloads × seeds | Baseline passes | Final passes | Baseline receipts | Final receipts |
|---|---:|---:|---:|---:|
| Published comparison | 23/24 | 24/24 | 18,430 | 18,432 |
| Additional weak links | 9/12 | 12/12 | 9,208 | 9,216 |
| First border stress set | 17/18 | 18/18 | 13,823 | 13,824 |
| Second border stress set | 23/24 | 24/24 | 18,428 | 18,432 |
| Final unused seeds | 12/12 | 12/12 | 9,216 | 9,216 |
| **Total** | **84/90** | **90/90** | **69,105** | **69,120** |

Three changes make up the final `reclaim` trial.

1. **Short range.** Use the `quiet` rule above at the outer sites. Keep
   the original 30 ms guards and three 209.408 ms SF10 opportunities. No
   extra map transmissions, carriers, control frames or queue entries.
2. **Medium range.** In seed 61427 the weak client at hub 2 could send, but
   12 attempts alone were insufficient. When an authorized device's estimated
   margin falls below −6 dB and every authorized device at the partner has at
   least 6 dB, book the strong partner to listen during the third repetition.
   The listening site gives up that transmission opportunity even if nobody
   sends. It may relay an alarm at least 20 seconds old. This `deficit` rule
   saved one report collected too late for both desks and another that had
   never reached home in the sensor run. The two final proofs for the slower
   incident came back at 177.471 seconds.
3. **Full border.** Keep 32 alert and 24 urgent reservations in one 192-entry
   queue, with routine admission below 136. At the **origin only**, an
   authorized alert arriving to a full queue may replace the earliest-expiring
   best-effort sample. Never displace a DM, proof, bulletin, urgent record or
   transit item. Refuse if no sample qualifies. Five queued export copies
   yielded across 90 runs, one in chat seed 61503 and four in sensors seed
   61608. Local collection still counts. The displaced export
   remains in the delivery denominator, even if it would have expired anyway.

Simply increasing the fixed reserve to 33/24/135 passed the first 54 runs
but still lost three copies in the next 24. Reserving the third MR position
for all marginal pairs (`paired`) reduced original native DM confirmations
by 57 and still failed one original run. A 0 dB cutoff (`guarded`) lost 39
native confirmations there. The narrower −6 dB cutoff leaves the original
MR calendars alone. This threshold was selected during development.

## Routine traffic and cost

| Metric | Original 24 baseline → final | All 90 baseline → final |
|---|---:|---:|
| Native DMs confirmed by conversation close | 189,130 → 189,130 | 704,342 → 704,344 |
| Native receipts within 60 s | 162,892 → 162,887 | 608,969 → 608,712 |
| Native group recipients within 60 s | 142,931 → 142,782 | 521,521 → 521,577 |
| Native group recipients by close | 152,166 → 152,165 | 558,797 → 558,806 |
| Samples collected in under 180 s | 512,992 → 513,031 | 1,918,390 → 1,918,428 |
| Total samples collected | 643,701 → 643,744 | 2,412,969 → 2,412,867 |
| Cross-border routine DM receipts within 180 s | 33,041 → 33,041 | 123,214 → 123,222 |
| Cross-border urgent DM receipts within 180 s | 9,147 → 9,147 | 34,431 → 34,430 |
| Bulletins at destination within 180 s | 2,872 → 2,873 | 10,829 → 10,822 |
| Samples at destination within 180 s | 82,944 → 82,946 | 310,738 → 310,763 |

The 90 trials per arm offered 707,826 ordinary native DMs, 559,599 group
recipient opportunities and 2,496,000 routine readings. Cross-border demand
included 262,800 routine DMs, 34,560 urgent DMs, 20,160 bulletins and 624,000
samples. Routine service is **not guaranteed unchanged**. The largest
single-run regressions included 21 fewer native DM confirmations, 149 fewer
group recipients within 60 s and 93 fewer fresh readings. Workload signatures
match, but changed transmissions can shift subsequent random RF draws.

Across all 90 full simulation windows, both arms sent 1,288,800 maps. The
candidate added 66 pooled uplink attempts and 35 neighbor copies, with the
same 12 colliding attempts. It reserved 8,640 MR listens and suppressed
three third repetitions. Native queue, downlink and peer high-water marks
stayed at 64, 185 and 192 entries. The existing 50% radio budget remains
in force. The fallback has a nonzero listening and forwarding cost.

## Repeat the experiment

Use Python 3.11 with assertions enabled from the repository root. Each
output must be new. Both commands below use the optional municipal backup.

```sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/rescue.XXXXXXXX)
python3.11 -B tools/loracell_municipal_rescue.py "$out/incident.csv" \
  --mix sensors --seeds 61330 --policies reclaim --inspect 2184
python3.11 -B tools/loracell_municipal_rescue.py "$out/matched.csv" \
  --workers 4 --policies current reclaim --seeds \
  61305 61319 61330 61342 61343 61353 61356 61359 \
  61417 61419 61421 61427 61501 61502 61503 61504 61505 61506 \
  61601 61602 61603 61604 61605 61606 61607 61608 61701 61702 61703 61704
python3.11 -B tools/test_loracell_municipal_rescue.py
```

Use `--policies current` with the same incident command to trace the failure.
Use `--reserve 33 24 --policies deficit` for the larger fixed alert reserve.
The [CSV](municipal-rescue.csv) contains 534 distinct rows including
screens. Compare `current` and `reclaim` at draw 0 and 32/24 for the 90 matched
pairs. Each seed runs balanced, sensors and chat workloads. Seed prefixes
613 through 617 correspond to the five table rows in order.

The exploratory `afterN` policies include repeat attempts and use sequential
map noise. In the original failed case only 4 and 10 of the tested 2, 4, 6,
8 and 10 miss thresholds recovered both receipts. The final family uses
calendar-indexed partner-map noise and limits switching to alarms that have
not attempted SF10. All 16 draws of `quiet` for sensors seed 61330 recovered
the alarm. These draws vary partner-map reception only. The model retains
the original paired link powers, 50% shared slow fading, independent fast
fading, interference notches and scheduled relay loss.

Only the final 12 pairs were held out from all tuning. The baseline also
passed those 12. These runs establish a regression target. Field reliability remains unverified.
Test whether a client missing QK can safely qualify the partner's signed
map for that one transmit window on hardware. The model assumes the
prearranged permission and sufficient timing accuracy. It cannot verify
clock error, antenna placement or receiver isolation.

Simulation data © 2027 Jonathan Yantis, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
