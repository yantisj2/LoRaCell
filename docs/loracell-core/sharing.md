# Share a LoRaCell 2G (TDMA) test case

[Digital twins](digital-twin.md) · [Tower diagnostics](diagnostics.md) · [Offline sharing tool](../../tools/loracell_share.py)

Use one JSON file to show a configuration problem or include the counters
from a matching tower observation. The recipient can inspect the entire
file, validate the topology and import a separate copy for simulation.
The tool has no network, serial, signing or installation step.

**Review the result before posting.** The topology, radio profiles, slot
assignments, capacity limits, enrollment policy, interface states and loss
pattern may identify a deployment even after names and IDs are replaced.
If that matters, reproduce the problem on a synthetic plan first.

## Prepare an issue attachment

Use Python 3.11 from the repository root. This standalone example starts
with the public two-site `fast` plan. Substitute a validated
[digital twin](digital-twin.md#builder-interface) for `fast.json` to share
your own case.

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/share.XXXXXXXX)
PYTHONPATH=tools python3.11 -B - "$out/fast.json" <<'PY'
import json, sys
from pathlib import Path
import loracell_config as config
import loracell_twin as twin
raw, plans = config.book()
Path(sys.argv[1]).write_text(json.dumps(twin.desired("fast", raw, plans["fast"])))
PY
python3.11 -B tools/loracell_share.py create "$out/case.json" --twin "$out/fast.json"
python3.11 -B tools/loracell_share.py inspect "$out/case.json"
~~~

For an observation, use the original twin and the matching `tower.json`
from the [offline watch example](diagnostics.md#try-a-watch-offline).
Run the next commands in the shell where you made that watch, with
`out` still pointing to the diagnostics directory.

~~~sh
python3.11 -B tools/loracell_share.py create "$out/watch.json" \
  --twin "$out/config/twins/solo.json" --tower "$out/five/tower.json"
python3.11 -B tools/loracell_share.py inspect "$out/watch.json"
~~~

If you already have consecutive observations of the **same client in the
same visit**, add `--following NEXT_RUN/tower.json` to the create command.
Check the private client inventory first. Matching local labels alone cannot
establish identity. The tool reconciles the next authenticated closing record
with the earlier watch and rejects missing or inconsistent records. Omit this
option when the follow-up is unavailable. No full-watch total is inferred.

Attach only the reviewed package to the GitHub issue or paste its
`inspect` output in a JSON code block. Include the public source revision,
expected behavior, actual result and simulation options such as seed and
load. Review those details for private paths and labels too. Keep the
original twin, capture directory, USB logs, keys and inventories private.

## Check and reproduce

Use a fresh destination. The importer creates only `twin.json` and, when
present, `diagnostics.json`. It refuses an existing directory. Replace
`$out/case.json` with the downloaded file when reading someone else's issue.

~~~sh
python3.11 -B tools/loracell_share.py verify "$out/case.json"
python3.11 -B tools/loracell_share.py inspect "$out/case.json"
python3.11 -B tools/loracell_share.py import "$out/case.json" "$out/review"
python3.11 -B tools/loracell_config_venues.py "$out/runs.csv" \
  --twin "$out/review/twin.json" --workers 1
~~~

The final command runs the paired venue model for the example's supported
two-site layout. Other topologies need a compatible study. Imported twins
use synthetic identities and are for offline review only. Never deploy them.

## What version 1 contains

- `format` is `loracell.share/1`. The required `twin` is a validated schema 1
  plan named `shared`. Manual plans use numbered boards, sites, home networks
  and cells with rewritten neighbor and directory references. Regional
  presets retain their compiler-required public identities. Version 1
  accepts up to 128 boards. Gateway, collector and peering plans are
  excluded because they can contain external identifiers or trust references.
- Optional `diagnostics` comes from local replay after checking the capture
  digest and binding against the supplied plan. It identifies the synthetic
  board, virtual or bench origin, QK9 or QKA profile, record size, calendar
  and counts. No raw rows, timestamps, session IDs, client labels, original
  digests or paths travel with it. `confirmed` covers only complete reported
  intervals. Compare it with `covered_turns` and report `outside_coverage`
  separately. On the five-second calendars (`five`, `five3`, `sr`, `mr`
  and `lr`), compare `next_window` with
  `echo_eligible`. The last snapshot has no return window. Optional
  `closed_watch` reports the earlier watch's full planned and confirmed
  counts and both directional confirmation counts. It leaves the covered
  counts intact. Never add the two totals together. These counters
  cannot reconstruct a capture, prove delivery to a person or establish
  hardware timing accuracy.
- `sha256` is the lowercase SHA-256 of the object without that field,
  serialized with Python's `json.dumps(sort_keys=True, separators=(',', ':'),
  allow_nan=False)` and encoded as UTF-8. Verification checks structure,
  digest, normalized topology and counter consistency. Anyone can recompute
  the digest. It establishes neither authorship nor the truth of an
  observation. Inputs must be regular UTF-8 JSON files up to 2 MiB each.
  Duplicate keys and extra package fields are rejected.
