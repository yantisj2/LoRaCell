# Compare QKA settings on one client

Use [lab_recipe.py](../../firmware/pair/lab_recipe.py) for one to three
temporary trials. Start with SR. Review losses and coverage before a
separate LR trial if SR must pass first. MR is available for a later
comparison. A sequence checks for complete reports, without making a
field acceptance decision.

## Rehearse offline

Use Python 3.11, a C11 compiler and Node.js at the repository root.
The default runs two virtual schedulers per trial. No USB port or visit
file is needed.

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/recipe.XXXXXXXX)
python3.11 -B tools/loracell_config_binary.py "$out/config"
twin="$out/config/twins/solo.json"
python3.11 -B firmware/pair/lab_recipe.py "$out/test" \
  --twin "$twin" --node solo --manifest "$out/config/manifest.json" \
  --run sr:6:50:-9 --run lr:6:50:-9 --match-order --end-visit
python3.11 -B firmware/pair/field_series.py "$out/test/01-sr" "$out/test/02-lr" \
  --twin "$twin" --node solo
~~~

Each `--run` takes four values in order.

| Field | Choices |
|---|---|
| [PHY trial](diagnostics.md#sr-lr-and-mr-phy-trials) | `sr`, `lr`, `mr` |
| Completed ten-second intervals requested | 1–59. Add 30 s of training and 10 s for the final return beat. |
| Report bytes | 16 for counters, 50 for maps and timing samples |
| Client drive in dBm | −9, −6, −3 or 0 within the local ceiling. Tower stays at −9. |

Use `--match-order` to hold the first trial’s channel order across the
sequence. Each live start still gets fresh authentication material. The
virtual runs use fixed test inputs with distinct synthetic session IDs.
Keep the private `recipe.json` and numbered folders together. Replay each
`tower.json` with [diagnostics](diagnostics.md). The final beat lies
outside full report coverage. Virtual results cannot qualify a radio.

## Authorized field use

Follow the [field visit procedure](diagnostics.md#authenticated-field-visit)
with matching builds and a local `--client-label` at USB preparation. Only
an owner adapter calling `lab_recipe.main(field_port=...)` can supply the
verified, exclusively held tower port. Add `--live --visit "$private/visit.key"
--client-label demo` to the recipe through that adapter, using the actual
label and a fresh output directory. A matching manifest is required.
The desired twin cannot verify installed firmware.

The host checks all requested drive settings, remaining starts and time
before opening the tower. Allow up to 50 s per start for clock acquisition
and alignment, plus a 12 s cooldown after a prior recorded run. Keep the
visit and its adjacent lease together. The client enforces its own limits.
An error or missing report stops the sequence without retries. A partial
return can still advance the lease. With no verified report the client may
have consumed a start without the host knowing. Check locally before reuse.

Only the final activation carries an optional `--end-visit` request to stop
listening. An interrupted sequence may never send it. If shutdown is
uncertain, follow the [local stop procedure](diagnostics.md#reboot-recovery).
A RAM visit ends on reboot. For a visit saved over USB, each accepted
start updates the T096 flash journal before transmission. Sending `!`
pauses listening until restart. To revoke the visit, wait for idle, send
`QL CLEAR` and check for `QL2 CLEARED`. Revocation leaves the key on flash.

© 2026 Jonathan Yantis. MIT.
