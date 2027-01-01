# From operator config to a tower image

[Start with the configs](configuration.md) · [Simulation and recovery](findings.md) · [Twin reader](../../tools/loracell_twin.py) · [Compiler](../../tools/loracell_config_binary.py)

**One candidate network, two ways to edit it.** Operators can review startup files in Git. A builder can read the same plan as JSON and edit each board's features, interfaces and policies. Compile either view through the same checks. Keep measured state separate. A stale tower report must never erase the operator's desired config.

For a measured input, use the [diagnostics CLI](diagnostics.md). It binds a tower observation to a validated desired plan and checks the review compiler manifest. You can price the same diagnostic demand on the ring, line and star without rewriting the observation.

## Change interface state

Keep `shutdown` or `no shutdown` as the last line of an interface stanza.
To change an existing interface in a validated plan, use the same commands
from Python with `tools` on the import path.

~~~python
import loracell_twin as twin

down = twin.interface_command(plan, "ridge", "lora0", "shutdown")
restored = twin.interface_command(down, "ridge", "lora0", "no shutdown")
~~~

Both operations return a new candidate and validate the entire topology.
A repeat with the same state keeps the candidate unchanged. Advance the
desired generation only for a changed plan. Read back actual state even
on a retry. Keep the configured channel, role and cell reserved during
shutdown. Topology validation checks the planned wiring. Operational
reachability needs separate observations.

The [W12 bench](../w12-tower.md#interface-control-and-the-digital-twin)
can apply these switches on a pair of authorized observers over USB.
Record administrative state, RF readiness and Wi-Fi association separately.
A successful switch does not acknowledge the entire binary configuration.

## Review a change offline

Use Python 3.11 and Node.js with its built-in crypto module. Choose a fresh output directory. No board, network connection, credentials or package installation is needed.

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/twin.XXXXXXXX)
python3.11 -B tools/loracell_border_plan.py --extract "$out/text"
python3.11 -B tools/loracell_config_binary.py "$out/review"
python3.11 -B tools/loracell_config_binary.py "$out/selected" \
  --plan "$out/text/fast.plan" --generation 2 --plan-version 1
python3.11 -B tools/loracell_config_venues.py "$out/fast.csv" \
  --twin "$out/selected/twins/fast.json"
python3.11 -B tools/loracell_config_binary.py "$out/rebuilt" \
  --twin "$out/selected/twins/fast.json" --generation 2 --plan-version 1
~~~

A `.plan` lists one sibling `.cfg` per board. Use one plan per change. The combined example export contains alternatives with reused node IDs. Its manifest is a catalog. Sending the catalog to a tower would be an error.

For a useful experiment, change `pairs 3` to `pairs 1` on both ends of the link in the selected JSON and rerun the venue study with a new output path. Changing only one end fails validation. Changing both ends reproduces the dimensions of the `dense` case. The full venue model accepts two symmetric sites with one, two or four SR cells each and dedicated links. Its projection uses counts and paired turns. It does not model arbitrary topologies, geographic interference or every directive. The other plans have the checks listed in the [study](findings.md).

### Builder interface

The following is the complete desired state for one network. Use one editable source per revision. A text import drops comments from the execution model. Keep original prose in Git. A JSON edit regenerates active commands with two-space indentation. Commissioning secrets, client credentials and measured state stay out of both formats.

~~~json
{
  "schema": 1,
  "plan": "solo",
  "nodes": {
    "solo": {
      "node": 101,
      "site": 1,
      "home": "5/34",
      "features": ["loracell", "directory"],
      "pps": true,
      "interfaces": {
        "lora0": ["access cell 1 profile sr channel-slot 1", "no shutdown"]
      },
      "router": [
        "dial-plan home", "enrollment invite", "reauth days 30",
        "directory single", "client-limit 1024", "storage flash"
      ]
    }
  }
}
~~~

In a future GUI, put the site graph, client load, turn counts and radio inventory on the first screen. Selecting an edge edits both endpoints. Before approval, show the config diff, matched baseline and candidate traffic, worst seed, capacity constraints, unreachable devices and recovery route. Keep the approved revision immutable. A separate view should show the last authenticated report, its age, the installed revision and any difference. No live management transport or GUI connection is in this prototype.

## Device format

The [compiler](../../tools/loracell_config_binary.py) emits one `.lcfg` per board, a review public key, per-plan JSON and a manifest. The payload digest is repeatable at fixed command order, generation and plan version. The whole-file digest changes because every export creates a fresh review key. The [Node helper](../../tools/loracell_config_sign.mjs) exercises [Ed25519](https://www.rfc-editor.org/rfc/rfc8032.html) using [Node crypto](https://nodejs.org/api/crypto.html) and checks changed and truncated payloads. Slot zero is for tests. The included public key provides no operator authority.

| Bytes | Content |
|---:|---|
| 24 | `LCFG`, schema u8, region u8, network u16, node u16, site u16, body length u16, generation u32, plan version u32, signer slot u16 |
| Variable | Ordered one-byte command numbers and typed arguments. Big-endian integers. Strings have a one-byte length and up to 32 ASCII characters. The review opcode list is in the compiler. |
| 64 | Signature over header and body. Encryption, admission and anti-replay protection are separate transport requirements. |

Use two 4 KiB config banks and reserve 64 bytes per bank for a commit record, allowing **4,032 signed bytes**. The original sizing tables reserve two 8 KiB banks. Shrinking that reservation frees 8 KiB per board. The example text also fits one erase page. The main saving from translation is over the air. Keep client tables, large policy objects and regional calendars separate and versioned. The images include references and small local rules.

[All 127 sizes](images.csv) include 43 hand-written configs and 84 regional examples. Median active text was 276 bytes before signing. Median signed binary was **122 bytes**. With a 24-byte network envelope and 16-byte fragment header, 176 bytes remain per 216-byte SF9 parcel. 125 images fit one forward parcel. The two gateways need two. These counts exclude return traffic.

| One queued update | Data parts | Spare link median | Busy link median | Busy link slowest of 16 | Mean busy-link RF time |
|---|---:|---:|---:|---:|---:|
| Median binary, 122 B | 1 | 4.1 s | 34.1 s | 224.1 s | 0.40 s |
| Largest binary, 195 B | 2 | 14.1 s | 78.9 s | 374.1 s | 0.75 s |
| Median active text with same envelope, 364 B | 3 | 34.1 s | 134.1 s | 634.1 s | 1.24 s |
| Maximum allowed image, 4,032 B | 23 | 474.1 s | 1,244.1 s | 1,894.1 s | 11.07 s |

[Replay results](push.csv) use the [study calendars](findings.md) with one confirmed fragment at a time, rounded up to 48-byte units, 3% per-transmission loss on LoRa and one attempt per direction per ten seconds at most. The ceiling is a synthetic transport stress case. The cut link starts at failure. Other transfers start at the scoring boundary. The two-hop ceiling case took up to 57.7 minutes. A partition has no bounded completion time. Normal updates should go over tower Wi-Fi when reachable.

## Proposed management contract

1. **Claim a board.** Use the same compatible software for multiple roles. Bind a unique device identity to an operator, allowed site, network and hardware capabilities out of band. A new board remains silent on service channels until authenticated. Require an existing trusted route or local commissioning for first contact. An isolated blank board cannot bootstrap itself over an unknown radio plan.
2. **Compare inventory.** The offline `reconcile` helper models an authenticated inventory separately from desired state. Missing or stale observations are unknown. Reject an unauthorized target, incompatible schema, absent PPS or required SD. A new board needs a separate claim. A reused generation with different bytes is a conflict. Matching bytes at the intended generation need no transmission.
3. **Stage one device at a time.** In production, pin an operator trust anchor independently. Bind the update to the enrolled device key as well as its logical target. Require a fresh authenticated session. Verify the signature, authority, exact length, generation, plan, role and local feasibility before writing the final marker. Read back the inactive bank first. The host models the commit decision and interrupted bodies. The flash driver, protected generation store, device-bound transport and real enrollment remain future work.
4. **Preserve a path home.** Stage both ends of a changed link under the old plan. Require both ready, a shared PPS activation time, a recovery window and an independent management path for risky changes. Avoid changing both directory holders at once. Require a fresh authenticated installed-state report before marking success. Restore an earlier policy as a newly signed higher generation. Never wrap a counter or let an unsigned status report authorize changes. See [RFC 9124](https://www.rfc-editor.org/rfc/rfc9124.html) for related manifest design principles.

## Future tower diagnostics

Keep reporting optional while the configs are under review. The [48-byte sensor record experiment](../../tools/loracell_tower_reports.py) budgets a version, flags, reporter ID, boot counter, cohort end, config generation, plan version and fourteen 16-bit values. These cover window length, planned DMs, delivery within ten seconds, returned receipts, sensor and alarm offered/completed counts, listener opportunities and first deliveries, TX deciseconds, peak queue, drops and retries. Authenticate the home scope outside the report. No message contents or client identifiers are required.

A proposed starting point is one report per site every **15 minutes**, batched four at a time at a trusted collector when available. Keep recent intervals locally. In a 24-site concentration test, all reports were ready together at one final SF9 hop. On the busy link 2,912 of 3,072 arrived before the next interval, using 7.63 RF seconds per hour. Sending each separately yielded 2,039. With a 15-minute link failure only 2,592 batched reports arrived. The [raw trials](telemetry.csv) cover 16 two-hour calendars, three reporting intervals, two batch sizes and three paths. There are no retries. These are independent transport budgets. Collection to the aggregator, end-to-end signatures and concurrent management traffic are excluded.

For service reporting, assign each outcome to one reporting owner and the cohort where it started. Close a cohort only after the receipt deadline. Deduplicate by home, reporter, interval, generation and plan. Flag missing, partial, overflowed or conflicting reports. Show coverage before quoting a ratio. Sum matched numerators and denominators. Use the maximum queue peak. Keep per-radio airtime separate before adding it across a site. A tower cannot count a message it never saw. A sender-side record or a controlled probe is necessary for an end-to-end SLA that counts blocked replies. The report experiment cannot certify an SLA.

© 2026 Jonathan Yantis. Text and code MIT. Original simulation tables CC BY 4.0.
