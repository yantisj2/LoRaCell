# Five-second bench checklist

Start with the [municipal profile](../../configs/pilot/municipal.json). Keep ATAK off through the first baseline. The simulator and host controllers can supply test vectors. The [paired diagnostic calendar](../loracell-core/diagnostics.md#five-second-diagnostic-calendar) exercises two authenticated exchanges per authorization frame on HTV4 and T096. The full routed service calendar and profile selection remain simulator work.

## Establish the offline reference

Use the [development setup](../../CONTRIBUTING.md#development-setup) from the repository root. Keep the JSON output and its fresh `artifacts/local/` directory with the revision used. Run with assertions enabled.

```sh
make compare
make simulate
make check
make smoke
python3.11 -B tools/simulate.py pilot run --graph ring --load event --seed 61319 --archive-control
python3.11 -B tools/simulate.py pilot run --config configs/pilot/shared.json --graph ring --load municipal --seed 61305
python3.11 -B tools/simulate.py pilot run --config configs/pilot/shared.json --graph ring --load light --seed 61330
python3.11 -B tools/simulate.py pilot commission --config configs/pilot/mobile.json --seed 61305
python3.11 -B tools/simulate.py pilot run --config configs/pilot/mobile.json --scene route --seed 61305
python3.11 -B tools/simulate.py pilot run --config configs/pilot/mobile.json --scene stress --seed 61305
python3.11 -B tools/simulate.py pilot run --config configs/pilot/mobile-three.json --scene route --seed 61305
```

Use the [24-site placement and scoring rules](../beat-stress.md#fixed-network). In each pair, match the offered load, graph, seed and radio placement. Count every planned turn, including blocked replies. A receipt counts when it returns to the sender. Score ordinary conversations by one hour from opening and ATAK messages before 180 seconds. Record the 60-second counts separately.

| Reference case | Expected simulation result |
|---|---|
| Municipal ring, 61305 | `five_second_queue` is `idle`. The 5 s arm gets 13,260 of 16,848 ordinary receipts within a minute and 16,633 by close. All 384 alarms meet 180 s. |
| Event ring, 61319 | Compare `regional60` against `previous`. Of 5,768 intended listeners, 5,213 hear the post within a minute at 10 s and 4,850 at 5 s. This regression occurs with ATAK off. |
| Shared, same case | Both fixed 5 s arms give identical ordinary outcomes. All 264 ATAK receipts return. `measured_tests_pass` is true. Ordinary confirmation is below 99%, so `joint_pass` is false. |
| Shared light ring, 61330 | Ordinary confirmation clears 99%. Only 66 of 72 point recipients get the point within a minute. `points_pass` and `joint_pass` are false. |
| Two radios per tower, 61305 | Three logical assignments expand to six review radios. Normal and degraded RF pass service and TX checks. Of 816 planned receipts, 816 and 815 respectively return before expiry. |
| Three radios per tower, normal RF, 61305 | Service passes. Peak site TX reaches 1,882.66 s per rolling hour, above the 1,800 s planning limit. `budget_pass` is false. |

These failures are regression cases. A successful command alone cannot clear a service target. Check the effect of changing the calendar (`previous` to `five_seconds`) separately from enabling ATAK (`five_seconds` to `shared`). The coexistence check inside `joint_pass` covers only the second comparison.

The [host C smoke test](../simulator.md) covers a separate outage controller. The native companions handle scripted CoT traffic over simulated links. Android interoperability and physical RF remain unverified.

## Record on the bench

1. **Baseline.** Record firmware revisions, radio placement, clock source, channel settings and offered workload. Compare the 10 s control with two service opportunities per 10 s authorization frame. Verify the 9.7–9.8 s beacon slot, guard time, drift, loss of lock and recovery.
2. **Queue and receipt handling.** Capture send, first receive and sender confirmation times. Check idle group retries at 5 s and DM or receipt retries at 10 s. A queued ordinary or urgent parcel takes precedence over an extra idle copy. Suppress return receipts and verify that delivery alone produces zero confirmations.
3. **Commissioning.** Repeat discovery, interrupted install, restart and persistent readback. A lost return path must time out. A missing installation report must hold the assignment until reconciled. Exercise rollback to the previous calendar before adding traffic.
4. **Optional service.** For fixed crews, compare the same ordinary traffic with and without two six-person teams at sites 8 and 12. For mobile, use three towers with one access and one feeder radio each, six packs of eight and two fixed gateways with direct desk links. Repeat crossings under loss. Measure actual peak TX, co-located radio interference, track age, point reach and sender receipts.
5. **Stop conditions.** Apply the [service and rollback checks](README.md#before-any-on-air-pilot). Keep mobile admission closed without a direct desk path. Record missed targets separately for ordinary traffic, ATAK and airtime. No live rollback or radio activation is automated here.

See [mobile placement and gates](mobile-methods.md), [commissioning fixtures](README.md#discover-and-commission-offline) and [verification limits](../loracell-simulator-verification.md).
