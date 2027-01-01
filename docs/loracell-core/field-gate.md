# Diagnose one field watch offline

Start with SR. Keep each client and placement separate. Review LR next and
use MR as a separate trial. Use the mixed `five` control to compare the
same client and placement under a different calendar. Record firmware,
power, antenna orientation, channel order and conditions alongside each
capture. Changing several of these together limits what a difference can explain.

From the repository root, point the [scorecard](../../firmware/pair/field_gate.py)
at an existing private capture and its desired twin.

```sh
PYTHONPATH=tools python3.11 -B firmware/pair/field_gate.py "$run" \
  --twin "$twin" --node solo --calendar sr \
  --issuer "$operator" --client "$client" --placement "$placement"
```

Supply the actual `--generation` and `--plan-version` if different from 1.
Add `--manifest "$manifest"` to check unsigned desired payloads. Use
`--following "$next"` for [receipt closure](diagnostics.md#sr-lr-and-mr-phy-trials)
from the next activation of the same client in the same visit. The next
watch contributes no turns to this score. Keep the JSON private.

## Find the first failure

1. Check origin, calendar and gaps. The tower twin may say SR throughout
   an LR or MR visit. The requested calendar must match the captured plan.
   Issuer, client and placement come from the operator. The scorer checks
   any recorded client label. Check physical identity, visit continuity
   and installation evidence separately. File digests detect changes but
   cannot authenticate the issuer or prove field placement.
2. Compare `confirmed` with `planned`. Each busy beat includes all 29
   diagnostic exchanges, including muted and blocked turns. Only a receipt
   back at its sender counts. A complete matching `witness.jsonl` or a
   valid closure supplies the full numerator. When both exist their slot
   counts must agree. Otherwise, without either source, use `reported`
   only for covered beats. The final beat and any missing reports stay
   outside that denominator.
3. Check `failed_by_slot` and `usb.failed`. For sequence *n*, the beat is
   floor(*n* / 30) and the slot is *n* modulo 30. A closure gives counts
   by slot only. The tower sees missing uplinks and missing downlink
   receipts. A transmitted uplink receipt may still be lost at the
   client. An exception with a null position cannot be localized.
4. Inspect `tower.trigger_exceptions` for sequence and HTV4 trigger
   bracket bounds in microseconds. Inspect `usb.tc_compare` for TC hardware
   compare offsets by SF and slot. Positive means late. The scorer
   interpolates between adjacent PPS captures as in
   [carrier.score](../../firmware/pair/carrier.py), adding airtime and
   30 ms for a client receipt. It reports signed and absolute distributions,
   sequences beyond ±5 µs and unscored commands. These measure command
   timing. RF emission and propagation require separate calibration.

The strict watch comparison uses `1000 × confirmed > 999 × planned`.
It stays null for virtual or unresolved watches. A clean short sample
cannot establish sustained field reliability. The probe exchanges do
not measure application delivery. Scheduled RF includes conditional
returns and excludes acquisition. None of the SR, LR or MR trials
qualifies 50% service load. A zero exit means the report was generated.
No output grants acceptance or authorizes hardware work.

Run the [offline regression](../../firmware/pair/test_field_gate.py) with
`PYTHONPATH=tools python3.11 -B firmware/pair/test_field_gate.py`
using Python 3.11 and a C11 compiler.
