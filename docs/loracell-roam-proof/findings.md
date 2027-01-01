# Fast roaming and pending DM receipts

**Adopt the one-round-trip request, bounded receipt cache and rotating admission turns for the next simulation profile.** The busy 24-site packet model cleared 99% eventual visitor confirmation in each pooled 2–5 minute group. Only 96 of 112 runs cleared 99% for visitors and residents together. Two-minute service remains sensitive to poor coverage. Two comparisons also show small losses for protected traffic. Treat this as an experimental operating point.

[Summary](summary.csv) · [Per-seed counts](seeds.csv) · [Paired changes](paired.csv) · [Coverage outlier](audit.csv) · [Simulator](../../tools/loracell_roam_proof.py)

## When the traveler actually leaves

Each row represents 16 four-hour runs on the same 24-site, 28-radio ring. The network carries roughly 7,200–7,300 ordinary DMs per hour including 288 involving visitors, plus alarms, routine readings, priority DMs and groups. The 672 scored runs include policy variants and controls, with 387,072 planned visitor turns. Only the paired control and final policy enter the operating comparison.

The first two percentages compare the prior exchange and the new policy on the same fixed itinerary. For each row 9,216 visitor turns must get a real receipt back to the sender before one hour from the conversation opener. The three remaining columns measure the new policy. “Both” counts runs clearing 99% separately for visitors and residents.

| Cohort | Stay | Prior policy | Fast + replay + rotation | Receipt ≤180 s | Timely activations | Both ≥99% |
|---|---:|---:|---:|---:|---:|---:|
| Original | 2 min | 86.91% | 9191 (99.73%) | 83.68% | 94.76% | 14/16 |
| Original | 3 min | 96.69% | 9207 (99.90%) | 89.58% | 98.77% | 15/16 |
| Original | 5 min | 99.31% | 9213 (99.97%) | 91.81% | 99.69% | 16/16 |
| New | 2 min | 85.37% | 9137 (99.14%) | 82.31% | 94.19% | 12/16 |
| New | 3 min | 95.26% | 9156 (99.35%) | 87.76% | 98.12% | 12/16 |
| New | 5 min | 98.19% | 9166 (99.46%) | 90.06% | 99.03% | 14/16 |
| Holdout | 2 min | 87.54% | 9186 (99.67%) | 83.64% | 94.70% | 13/16 |

At two minutes the three cohorts together went from 23,946 to 27,514 confirmations out of 27,648. Backhaul dropped from 2,748 to 2,550 aggregate TX seconds per hour. The one-round-trip policy freed more scheduled backhaul than the extra proof copies used. This result does not mean the radio is always reachable. Visitors were off service or occupied with admission in 41.3% of two-minute client beats, versus 70.1% under the original exchange. At three and five minutes, the new policy lost 27.6% and 16.4% of client beats to the same causes.

### Why the baseline differs from the previous 97.95%

The [previous fixture](../loracell-policy/findings.md) lets an unfinished move run long and skips the next move. The same two-minute control reproduced 97.95% on all planned turns and 133 missing receipts after delivery. Keeping that behavior, the receipt journal alone reached 9,124/9,216 (99.002%), fast authorization alone reached 99.46%, and both reached 99.63%, with two missing receipts after delivery. Group reach within 60 s fell from 91.00% to 89.20% in that combined comparison.

The stricter fixture forces the next stop on time, counts every abandoned visit, and rounds 12 s of overlap down to one full beat. That is why the original-seed two-minute control fell to 86.91%. It is a stress case for moving across short-range cells. A system that can stay attached to a broad cell should usually do so.

## Which changes helped?

The original 16 seeds under the stricter two-minute deadline isolate the receipt journal and the shorter exchange. Setup time limits how often a cached proof can actually be delivered.

| Two-minute change | Receipts | Proof ≤180 s | Missing proofs after delivery | Backhaul TX s/h | Both ≥99% |
|---|---:|---:|---:|---:|---:|
| Original exchange | 86.91% | 51.71% | 517 | 2,750 | 0/16 |
| Receipt journal only | 91.73% | 52.22% | 147 | 2,754 | 0/16 |
| Fast request only | 98.55% | 82.18% | 66 | 2,581 | 7/16 |
| Both | 99.37% | 83.14% | 11 | 2,580 | 12/16 |
| Both + SF10 when weak or delayed | 99.41% | 83.97% | 3 | 2,583 | 11/16 |
| Also filter replay and allow DM redelivery on a return visit | 99.82% | 83.12% | 9 | 2,551 | 15/16 |
| Also rotate opportunities | 99.73% | 83.68% | 14 | 2,551 | 14/16 |
| Filtered replay, one in ten shortcut contexts missing, no rotation | 99.63% | 80.84% | 14 | 2,572 | 14/16 |

Rotation is for fairness. In the new two-minute cohort it raised 9,120 confirmations to 9,137, enough to clear 99%. It cost eight confirmations on the original cohort. At the same load the separate holdout reached 9,186/9,216. Client RF conditions still dominate the worst outcomes.

In seed 81504, two synthetic visitors with simulated median SF7 downlink margins of −9.5 and −6.7 dB accounted for 43 of 54 missing confirmations before rotation. The first could not get past the schedule and eligibility check in 1,308 of 1,353 attempts. After rotation the two missed 39 turns between them and all other visitors got every receipt. The weakest still missed all 24. See the [per-traveler audit](audit.csv). In the new two-minute cohort, visitors classified weak at initialization received only 2,928/3,000 confirmations (97.60%). The nominal 99% target cannot be offered to every client.

For one-minute visits we also ran the selective policy before rotation on the original cohort. It confirmed 95.21%, with only 57.20% of visits activated in time. The next intervention should address hearing the schedule and avoiding unnecessary handoffs. Sending more duplicate DMs cannot help a traveler who never gains service.

## Did other traffic lose service?

Each arrow compares the strict control with the full rotating policy. These are independently scored resident and group populations. An alarm counts only if it arrives before expiry.

| Cohort | Stay | Residents | Routine | Alarms received / 6,144 | Group listeners | Group ≤60 s |
|---|---:|---:|---:|---:|---:|---:|
| Original | 2 min | 99.61% → 99.62% | 98.55% → 98.50% | 6139 → 6142 | 99.86% → 99.86% | 89.44% → 90.29% |
| Original | 3 min | 99.63% → 99.64% | 98.53% → 98.49% | 6141 → 6142 | 99.86% → 99.84% | 89.71% → 88.98% |
| Original | 5 min | 99.62% → 99.62% | 98.55% → 98.49% | 6142 → 6142 | 99.85% → 99.87% | 90.40% → 90.35% |
| New | 2 min | 99.50% → 99.46% | 98.45% → 98.43% | 6138 → 6141 | 99.62% → 99.42% | 85.96% → 87.84% |
| New | 3 min | 99.50% → 99.49% | 98.41% → 98.49% | 6139 → 6137 | 99.41% → 99.51% | 86.55% → 87.30% |
| New | 5 min | 99.50% → 99.48% | 98.41% → 98.43% | 6139 → 6133 | 99.39% → 99.59% | 86.22% → 85.89% |
| Holdout | 2 min | 99.70% → 99.69% | 98.42% → 98.46% | 6142 → 6140 | 99.89% → 99.89% | 87.09% → 86.75% |

Across the 112 matched runs per arm, the change gained 4,419 visitor confirmations and 18 group listener decodes. It lost 101 resident confirmations out of 1,557,174, 69 routine readings out of 1,576,960 and three alarms out of 43,008. Group reception within a minute improved by 423 listener decodes out of 142,695. These sums give the two-minute scenario more weight because it has an extra holdout cohort.

Two negative differences merit follow-up. In the new two-minute cohort resident confirmation fell 0.0344 percentage points (paired interval −0.0665 to −0.0004). In the new five-minute cohort six additional alarms missed expiry, a drop of 0.0977 points (−0.1790 to −0.0326). These are exploratory comparisons across many outcomes. They rule out a blanket claim that residents and sensors are unaffected. Keep alarm and resident service ahead of discretionary replays and measure missed deadlines by scheduling cause in the next trial.

The largest two-minute resident declines in that cohort were 18, 17 and 16 receipts in seeds 81500, 81506 and 81515. In the five-minute alarm comparison, seed 81506 lost two additional alarms. Seeds 81502, 81503, 81512 and 81514 each lost one. The experiment does not establish which individual losses were caused by contention versus altered RF draw order.

## How the serving network authorizes a move

On access, LoRa PHY carries synchronized QK-TDMA grants, uplinks, downlinks and shared retries. On backhaul, scheduled LoRa carries 216-byte maximum parcels, including a 24-byte envelope, with short forwarding handles, hop custody and duplicate suppression. Multiple radios at a site use local Wi-Fi/IP. The proposed security layer authenticates and encrypts traffic. The simulator charges modeled records and treats credential verification as a policy outcome.

Keep one authority for a visitor. In the packet tests that authority is home. The [previous design study](../loracell-policy/findings.md) also supports testing a 30-minute delegation for a known district when the path home is long. A delegate needs exclusive scope, a generation and an expiry. This sweep adds no credit for regional delegation, extra listening towers or additional radios.

1. The target has a scheduled opportunity. An already registered client must hear the target schedule and send a fresh authenticated request for that target and beat. The simulator budgets 12 extra bytes for fast admission and up to two four-byte identifiers for outstanding DMs. The maximum request is 70 bytes. A new client uses the original enrollment path.
2. The target relays the request to the authority in a regular 48-byte control record. Policy must permit the visitor. A missing shortcut returns to the existing check, grant, offer, proof and commit path. If access is denied, do not activate the client. A deployment must validate session, target, freshness, network scope, revocation and admission capacity.
3. The authority commits one newer binding, returns permission to the target and releases the old locator. An idempotent retry may repeat the ready notice. A late generation cannot reopen an earlier binding. A 64-byte activation downlink must succeed before the traveler switches. The target cannot approve itself. An unreachable authority leaves the client waiting.
4. Home retains up to eight original endpoint receipts per visitor, each until its message expires or 15 minutes elapse. This costs at most 384 bytes of sealed records per visitor, or 9 KiB for 24 visitors, before metadata. Existing recent history remains separate. This is a sizing estimate. No new memory allocation was tested on hardware.
5. The client lists the two oldest pending IDs it knows about. When that list is complete, home suppresses receipts already known to be unnecessary at the time of the request. It preserves later arrivals and avoids resending DMs for which home has seen the actual receipt. Home can replay a missing proof from the cache without asking the recipient to regenerate it. Each copy traverses a real scheduled route. A revisit permits one new delivery per attachment. The endpoint still counts a DM and its proof once.

A client request that names a pending ID never proves receipt. Admission, backhaul custody and an end-user receipt remain separate. The simulation abstracts successful authentication and uses object serials for stable IDs. It does not implement a new wire format, key exchange or cryptographic validation. The assumed byte allocations need a wire review. The design draws on [single-round-trip reauthentication in RFC 6696](https://www.rfc-editor.org/rfc/rfc6696.html) and [network-assisted handover buffering in RFC 5949](https://www.rfc-editor.org/rfc/rfc5949.html). LoRaCell uses its own control records.

## How to apply the policy

Prefer a usable MR or LR connection for a moving vehicle. Allow an elective switch when one candidate stays at least 6 dB stronger for two observations, with an immediate attempt on actual loss. A second authorized tower may listen without taking ownership. Keep unchanged routes quiet, protect withdrawals and reconcile stale generations before allowing service. These prior recommendations define the operating policy for this study. The forced itinerary deliberately removes client discretion to stress handoffs. The graph and authorized route set stay fixed, and there is no assumed cooperative reception benefit.

The **rotate** option changes who gets the next existing handoff opportunity. After a selected traveler gets a turn, put it behind other waiting travelers. A missed opportunity still consumes that reservation. Give the next turn to a waiting client even if the first is struggling to hear the grant. The experiment assumes the same scheduled contender selection as the existing operator model. Actual network-side discovery of an unregistered arrival and contention for a first request still require separate testing.

### Scope and measurement

- The [24-site operator network](../loracell-operator.md) has four dual-radio MR core sites, four SR towns and sixteen SR extenders. The ring uses 28 radios, 36 network prefixes across two regions, 352 residents and 24 roaming visitors. Each visitor moves among three SR extenders. Every site has a clock. Links between sites use LoRa, with short local Wi-Fi between co-located radios. There is no internet, inter-site IP, client-to-client shortcut or added RF gain.
- Each simulated run lasts four hours. Score the middle two hours by conversation opener. A six-turn conversation has one hour from its opener for all endpoint receipts to return. Count unsent replies as misses. A receipt within 180 s is measured from the individual turn becoming ready. Timely setup requires activation strictly before the next scheduled departure. An eventual receipt can arrive after multiple moves.
- Every 16-seed row has 9,216 visitor DMs, 225,280 routine readings and 6,144 critical alarms. Resident, group and DM demand are matched within each seed. Group counts measure resident regional subscriber decodes. Guest permissions cover only DMs and receipts. Control and backhaul counters cover all four hours. TX seconds per hour sum over radios using concurrent frequencies.
- There is one existing SR mobility opportunity per site per beat, a 30 ms guard and a 400 ms maximum individual transmission. SF8 is the default. The margin, select, cold and rotate variants use SF10 for the request or activation if the estimated margin is below 6 dB or setup has lasted at least 50 s, only when it fits. This change cannot help a client that cannot hear the schedule in the first place. Control airtime comes from the normal schedule.
- The historical model skips a planned move while the previous one is outstanding. The stricter model advances the traveler regardless, ends service after the last full 10 s beat in the 12 s overlap, discards abandoned visits and counts them against the denominator. A missed activation can leave the last committed locator different from the last usable one. The next generation retires the last committed locator. No late activation earns credit for a departed stop. The simulator has a common event clock and can invalidate a transaction at departure. Real implementations need deadlines and fencing for late traffic.
- The motion schedule is synthetic. Initial RF strata and the per-client link budget follow the visitor between cells. A persistently poor client can therefore remain poor across multiple sites. The model does not follow a measured road or generate independent target-site path loss. Traffic traces match by seed. Changing scheduling can change RF draw order. The [verification limits](../loracell-simulator-verification.md) apply.
- [Paired changes](paired.csv) are percentage-point differences against the appropriate control. Intervals use 5,000 paired resamples of the 16 whole seeds, with replacement, seed 81599. These intervals are descriptive, including zero-event rows. They do not establish a non-inferiority margin or independent field reliability.

## Reproduce the study

Use Python 3.11 at the repository root. The [packet study](../../tools/loracell_roam_proof.py) uses the existing operator and simulator modules. The [report checker](../../tools/loracell_roam_report.py) verifies trace pairing, complete seed sets, movement and failure counts. A separate [audit](../../tools/loracell_roam_audit.py) diagnoses the outlier. Each output must be new. The following commands use a Bash shell. In the CSVs, base, journal, fast and both keep the earlier movement behavior. Travel is the fixed-departure control. Carry and quick isolate receipt retention and the short request respectively. Mobile combines them. Margin adds conditional SF10 and select adds replay filtering with attachment-scoped data redelivery. Cold tests missing context on select. Rotate adds the admission queue change to select.

~~~bash
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/roam-proof.XXXXXXXX)
sim=(python3.11 -B tools/loracell_roam_proof.py)
fresh=({81500..81515})
holdout=({82600..82615})
"${sim[@]}" "$out/primary.csv" --workers 8 --trials base journal fast both travel mobile margin select rotate
"${sim[@]}" "$out/fallback.csv" --workers 8 --profiles two --trials carry quick cold
"${sim[@]}" "$out/minute.csv" --profiles one --trials select --workers 8
"${sim[@]}" "$out/fresh.csv" --seeds "${fresh[@]}" --trials travel select rotate --workers 8
"${sim[@]}" "$out/holdout.csv" --seeds "${holdout[@]}" --profiles two --trials travel rotate --workers 8
python3.11 -B tools/loracell_roam_report.py "$out/results" "$out"/{primary,fallback,minute,fresh,holdout}.csv
python3.11 -B tools/loracell_roam_audit.py "$out/results/audit.csv"
python3.11 -B -m unittest discover -s tools -p 'test_loracell_roam_proof.py'
~~~

The original seeds are the 16 entries in [the operator fixture](../../tools/loracell_operator.py). The new seeds are 81500–81515. Rotation was proposed after reviewing those runs. The two-minute holdout uses 82600–82615, selected before seeing the results. Preserve the groups separately when interpreting generalization.

During the first comparison a parent model reused the experiment label. The three affected labels were recovered from fixed job order and checked against seed, profile and actual proof/fast request counters. All eleven two-minute variants for seed 61305 were replayed with an independent label field and matched all shared counters. The baseline matched all 48 earlier control rows. Only the final label field is used by the reproduction commands.

Original study text and scripts © 2026 Jonathan Yantis, MIT. Original simulation data © 2026 Jonathan Yantis, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). These are offline packet simulations with no hardware or production changes.
