# Plan a LoRaCell 2G (TDMA) auto-mesh test with Astra

[Example configuration](../../configs/auto-mesh/town.json) · [Validation tool](../../tools/loracell_auto_mesh.py) · [Region 1 assumptions](../region1/region1.md)

Use Astra 6.3, another coding agent or the commands below to test a
prospective private network. The example starts with one authorized fixed
founder and three sites in Extend mode. It asks which sites join and how
many messages get receipts while the network grows.

This is an **offline simulator configuration**. No site is provisioned.
The runs use synthetic neighbors, assumed timing and authorization, and
host-compiled admission and queue code. They cannot establish coverage,
regulatory compliance, installed RAM use or working mesh firmware.

## Run the example

Use Python 3.11 and a C11 compiler named `cc` on macOS or Linux. From the
repository root, keep the template intact and make a new working copy.

~~~sh
mkdir -p artifacts/local
work=$(mktemp -d artifacts/local/auto-mesh.XXXXXXXX)
cp configs/auto-mesh/town.json "$work/test.json"
python3.11 -B tools/loracell_auto_mesh.py "$work/test.json"
python3.11 -B tools/loracell_auto_mesh.py "$work/test.json" --growth --out "$work/growth.json"
~~~

The first command validates the fields and models admission for up to
two hours. Inspect the parent, initial neighbors and join time of each
site. A null `joined_s` means it did not join. A partial network is a
valid test result. The second command repeats placement and scores an hour
of traffic from founder startup with a three-minute drain. Output files
must be new. Omit `--out` to print the report.

## Customize the copy

| Field | What to enter |
| --- | --- |
| `schema`, `region` | Keep both at 1. This model supports one private network in logical Region 1. |
| `founder`, `extensions` | One fixed founder and 1–23 extensions. Use unique aliases of up to 32 lowercase letters, digits or hyphens, starting with a letter. Order assigns aliases to synthetic sites. |
| `shape` | `towns`, `corridor`, `dense`, `ridge`, `scattered`, `valley` or `islands`. Choose a rough layout. Names do not encode geography. |
| `plan` | `survey` assumes complete two-hop knowledge. `partial` hides about 10% of indirect conflicts. `one-hop` uses direct neighbors only. |
| `mobile_percent` | 0, 10, 25 or 50. The model selects eligible leaves. Check `moving_sites` for the actual count in the growth test. |
| `load` | `mixed`, `busy` or `storm`. See the [traffic definitions](../region1/region1.md#reproduce). |
| `seeds` | A nonempty list of distinct integers from 0 to 2147483647. Keep the same seeds and site order when comparing assumptions. |

**Regional limits.** Region 1 is a private address space. It grants no
frequency or transmit permission. Keep the intended jurisdiction, band,
equipment and site authorization as separate review questions. Leave
them unresolved if unknown. The simulator picks a synthetic network
number and uses one radio per site. Do not supply a real network ID,
coordinates, radio parameters, keys, serial numbers or a device port.
For multiple authorities, see the [separate peering study](../region1/region1.md).

## Read the results

Compare `installed` with `requested` for every seed. The admission counters
explain failures. `last_join_s` only describes successful joins.

For `--growth`, report `dm_ok / dm_n` for receipts back at the sender by
180 seconds. `dm_delivered` counts arrivals. `group_ok / group_n` counts
intended listeners reached in 60 seconds. Samples and alerts each use
their own `_ok / _n` counts and a 180-second deadline. Keep traffic from
unserved sites in every denominator. `peak` tracks the busiest modeled
queue against its existing 192-entry limit.

For example, seed 61305 in the supplied template admitted 4/4 sites
and returned 559/576 DM receipts. A successful join alone does not
establish reliable service. Compare more seeds before planning a trial.

## Prompts to give an agent

> Read AGENTS.md and the auto-mesh guide. Prepare an offline test for a
> hall and five roadside extensions in a corridor. Use synthetic aliases,
> mixed traffic and seeds 61305 and 61306. Show the config, run placement
> and growth, and list any unserved sites. Leave radio settings alone.

> Keep the layout, workload and seeds from my first test. Compare survey
> with partial knowledge. Return per-seed join counts, DM arrivals,
> receipts and planned totals. Flag unknown local radio constraints and
> keep both reports in separate files.

© 2027 Jonathan Yantis. MIT. Generated simulation results are CC BY 4.0.
