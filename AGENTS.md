# Working on LoRaCell 2G (TDMA)

Read [README.md](README.md) and the [simulator guide](docs/simulator.md)
before changing the model. Use Python 3.11 from the repository root.

## Customize an auto-mesh test

For Astra 6.3 or another agent, follow the [offline guide](docs/loracell-core/auto-mesh.md).
Ask for the site count, one founder, rough layout, mobility and expected
traffic. Use synthetic aliases and state assumptions for missing details.
Copy `configs/auto-mesh/town.json` to a fresh directory in `artifacts/local/`.
Run `python3.11 -B tools/loracell_auto_mesh.py "$work/test.json"` and repeat
with `--growth`. Report per-seed joins, failures, delivery and returned
receipts over all planned messages. Preserve the original queue limits.
Region 1 is a logical address space. Flag unresolved local radio constraints
and keep credentials, device settings and installation out of this workflow.

Keep the [radio image profiles](docs/loracell-core/radio-images.md)
and test credentials outside network planning. Never infer a power setting
or permission to transmit from a simulation.

## Code and tests

- Start with `tools/simulate.py`. It selects runs, checks pairing and
  formats results. Keep scheduling and RF logic in the study modules.
- `tools/loracell_service.py` runs the 24-site policy.
  `tools/loracell_delivery.py` scores delivery and receipts.
  The outage studies compile `tools/loracell_r2/controller.c` on the host.
- Use `tools/simulate.py region1-upgrade` for the current extension study.
  Two branches use the coordinated calendar and one-beat feedback. Keep
  `--compare-early` for the historical controls. The [ad hoc guide](ADHOCNET.md)
  links the inputs and replay commands.
- Run `make compare` for saved data and `make simulate` for a fresh
  comparison. Run `make check` before submitting a change. Use
  `make smoke` after changing the C controller or its adapter.
- Add a small regression case for changed behavior. Keep assertions enabled.
  Full sweeps are expensive. Use targeted seeds for development.

## Evidence and releases

- A receipt counts only on return to the sender. Count every planned turn,
  including blocked replies. Compare matched workloads and report failures,
  denominators, deadlines, seeds, topology and radio placement.
- Keep modeled behavior, compiled controller results and radio observations
  separate. Preserve the limitations in [verification](docs/loracell-simulator-verification.md).
- Treat files in [the frozen manifest](docs/qk-cell-v1.sha256) and published
  paper manifests as immutable evidence. Save new runs in
  `artifacts/local/` with a fresh cache. Publish reviewed changes as
  separate studies or editions with sources, licensing and provenance.
- Edit site sources under `sites/loracell/`. Run `make site` after
  changing inputs and `make check-site` to verify them. Keep generated
  downloads and chart data out of Git.
- Keep private notes, credentials, device identities, raw logs and builds
  local. Do not deploy, push, publish or operate hardware without explicit
  authorization. No hardware or private environment is needed for tests.
