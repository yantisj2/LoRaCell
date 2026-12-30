# A smaller implementation of the QK cell service

Offline design and simulation · Jonathan Yantis · MIT · Generated data CC BY 4.0

**Use one fixed family of cell layouts, one retry decision table and eight recent peers per sleeping client.** Keep SR leases, gap repair and the existing radio schedule. The combined candidate matched the original service metrics in 36 paired four-hour trials. A packed list of short seat numbers also leaves space to identify successful shared uploads. The complete grant codec and loss of uplink feedback still need testing.

This is a proposed implementation boundary for the [occupancy plan](qk-cell-load.md). No device targets or over-the-air compatibility commitments are involved.

## Division of work

| Owner | Implement once | Leave out of the first implementation |
|---|---|---|
| Shared library | Fixed layout descriptors, beat and row selection, bounded field readers, hop derivation, expiry and authorization checks, authenticated envelope and message ID handling | Simulator options, peer-specific PHY negotiation and arbitrary executable schedules |
| HTV4 tower | One seat table, one due-work scheduler, priority queues of references to stored records, group repair coalescing, independent PPS gate and a per-link custody window | A separate scheduler for every profile, per-subscriber delivery tracking for broadcasts, client power-state prediction |
| Nordic client | Current admission and assignment, next radio actions, sensor FIFO, private outbox, paging, small peer history, gap masks and requested receipts | Region topology, a copy of the entire tower schedule, route computation and per-subscriber feedback |
| Tower transport | One next-hop interface. Stable routes via IP or two LoRa nodes with a short BLE transfer. Preserve the same message ID across links. | Running a mesh-routing algorithm on clients, forwarding a tower clock or treating BLE writes as evidence of peer delivery |

Keep IP and BLE transport framing separate where their failure modes differ. Keep one copy of a sealed message and schedule retries by reference. For an RF link keep the existing eight-parcel selective window, 20-second retry threshold, four return opportunities and quiet heartbeat. Reuse the same storage and duplicate checks across retries. A tower must commit custody before acknowledging. Reserve storage for accepted records, apply backpressure before accepting more and retain pending records through restart. The simulator's unlimited observation logs are unsuitable as device queues.

### Tower

1. Generate four immutable timing templates from the selected [focused layout](qk-slots.md). Beat 0 uses full management timing, 9 compact management, 6 and 12 full data, and the other 14 compact data. The two management beats have different jobs. The 16 primary rows, live assignments, authenticated beat and keyed channels still vary. Generate only the local radio's actions from these tables. Confirm a different plan with a signed full schedule at a coordinated boundary. Defer live frame synthesis.
2. Use one current grant parser with a full-schedule extension every 60 seconds. Never depend on a chain of previous grants. A missed grant suppresses TX. A lost layout requires the next valid full grant. Use a single eligibility check before every timed send, including retries. Require the current trust and serving context, fresh authenticated admission, valid timing through packet end and an assigned opportunity. Retain PPS, the QK timing gate, the hopping plan and 400 ms burst limit. Missing timing can permit listening only.
3. Track an expiry for confirmed private readiness per seat. Only a decoded upload supplies the evidence for that extension. The tower has no reason to mirror a client's peer history. Keep a one-bit record on the outstanding downlink if the initial send required paging. Discard it with the job. This replaces a growing set of historical message IDs in the simulator.
4. Keep fresh posts, scheduled copies and requested repairs in priority order with a common expiry check. A repeated job references the original sealed object. Select a different eligible channel for the copy. Honor the existing retry caps and omit a send if its authority or deadline has expired.

The table below replaces the additional blind-copy decisions formerly spread across the standby, slot and conversation layers. Apply the first applicable private rule. Delays are relative to the preceding send. A position becoming due does not bypass paging, channel or grant checks.

| Condition | Next opportunity |
|---|---|
| First send required paging | After copies 1 and 2, wait 3 and 6 beats respectively |
| First active SR copy while the site has a live assignment | Next eligible slot, possibly this beat |
| Marginal active private destination, estimated margin below 6 dB | After copies 1 and 2, wait 1 and 12 beats respectively |
| Regional at MR or LR, after the two ordinary group sends | Wait 12 beats for a third copy |
| Otherwise | Use ordinary gap recovery within the existing cap |

A marginal SR destination can receive the quick second copy and the delayed third. The table does not replace the first two group sends, normal feedback or the [optional verified application receipt](qk-delivery.md).

### Client

- Keep three independent deadlines for admission, chat access and listening. A 40-second lease can lapse while the client stays admitted. Check the grant every 30 seconds in standby and every 10 seconds while active. Preserve separate checks for queued work, feedback and sensor opportunities. Live subscribers continue listening.
- On private activity start a 90-second hold. Extend to 180 seconds for opposite-direction activity with the same peer within 18 beats. Keep the last eight peers with two saturating ages each. On a ninth peer, replace the least recently used record. Missing history gets the short hold and never shortens an existing one. The eight records hold **48 bytes of fields** if a peer reference is four bytes and each age one byte. This excludes alignment, peer bindings, indices, queues, keys, stacks and radio buffers. Clear stale state on context change and after sleep spanning the history horizon. Never use this cache for replay protection or durable receipt deduplication.
- Preserve the SR pipeline with three upload windows. Each can carry up to two sealed messages. Represent the outstanding batches by at most three descriptors pointing into the outbox. A blind repeat uses the same batch. Resolve feedback on the next beat. Reserve space for unconfirmed entries so returning a failed batch cannot overflow the queue. Finite memory behavior with all entries in flight still needs a device-level test.
- Reuse the ordinary primary or data uplink to report missing group sequences. Keep repair requests coalesced. Sensors use bundled custody feedback and multicast remains best effort to listeners. A private application receipt is opt-in and never requests another receipt. Keep durable IDs and expiry through roaming. Discover cells locally and require fresh authenticated admission on a context change. A short seat is valid only within the current binding.

## Resolving contention feedback

An exclusive position can refer to its known owner by a success bit. A shared-position success bit alone is ambiguous if the receiver decodes one of two competing clients. The trial assumes **one winner ID per successful shared position** in previous-beat bitmap order, followed by the private address history. Bind both to the authenticated sending tower, session, map generation, direction, previous beat and position. Require an exact match to the outstanding attempt. A missing or mismatched result stays unconfirmed. Do not recycle an ambiguous seat binding. A link result cannot establish application delivery.

Use a single fixed-width ID reader with widths derived from the seat count. Preserve the 64-byte tower signature, 16-byte AEAD tag, 16 common bytes, four SR lease IDs or one MR/LR ID, two or one history-count bytes, and one paging byte. These sum to 103 or 99 fixed bytes. The bitmap and four counts delimit a single packed list. The [reference routines](../tools/qk_policy.py) encode least-significant bits first, reject nonzero padding and check lengths. They implement only that list.

| Role | Bits/ID | Maximum shared winners incl. fallback | Max private selectors per beat | Compact budget | Guaranteed history |
|---|---:|---:|---:|---:|---:|
| SR | 7 | 19 | 12 | 152 B | 3 beats |
| MR | 6 | 3 | 3 | 111 B | 4 beats |
| LR | 5 | 2 | 3 | 111 B | 4 beats |

Write current winners first, then include up to four complete beats of selectors. If necessary, zero the oldest count and omit that beat. Even the maximum SR demand for three beats requires only 103 + ceil((19 + 36) × 7 / 8) = 152 bytes. The fourth beat fits under most loads. All four relay ACK opportunities remain unchanged. The full 160 / 128 / 128 B schedules are charged at their original sizes. The model assumes the same dynamic allowance within them, leaving 8 / 17 / 17 bytes for additional layout fields.

The sizes assume the common block fits the position bitmap and remaining fields, and the receiver knows which prior positions were shared. A client missing the prior map must still be able to parse the current grant independently. A final field layout must make the winner count unambiguous from the current grant, for example via a signed count in the common block. The study does not prove that allocation, complete ACK correlation, capture behavior or feedback loss recovery. Keep these as the next packet-level tests before freezing the format.

## What the comparisons showed

The [study driver](../tools/qk_simplify.py) ran 264 four-hour simulations across the existing 24 towers, with mixed IP and two-radio BLE branches, 5% trunk loss, no additional gain, 30 ms data guards, three-minute sensing and live groups. Each candidate used the same offered conversations, members and shadow paths as its paired reference. Service order can change the order of packet noise draws. Use the [occupancy study's definitions](qk-cell-load.md#method-and-reproduction) for busy-hour rates, one-hour expiry and listener counts.

### Simplifications that preserved the observed service

- The four timing templates generated identical event tables and budgets for all 18 phases. In 12 paired trials the consolidated repeat logic gave identical recorded network and per-role results, including airtime.
- Four peer records evicted 4,960 still-recent entries in 12 trials and changed service in one busy trial. Eight evicted 22 in 36 trials, all with four concentrated SR speakers and other remote contacts. The eight-entry candidate matched the reference in all 36 pairs. A ninth recent peer could still change a future listening interval.
- With one byte per shared winner and address, the unbounded list would exceed the RF budget on 1,243 of 1,036,800 compact grants. Trimming whole history beats across both grant types shortened 1,505 grants. One busy trial changed, yielding seven fewer core readings, three fewer regional, 51 fewer event and one fewer weather listener receptions overall. This small difference in one trial does not establish a general loss rate.
- Packed IDs reduced shortening to **3 of 1,244,160 total grants**, including two compact grants. All three came from SR under 50% extra traffic. No pending private repair lost a selector it needed. The combined eight-peer, packed-ID policy matched recorded service in **36 of 36 pairs**. Service comparison covers per-role delivery latencies, counts and five-minute slot totals, aggregate sensor and group results, relay counters and client listening and TX budgets. Tower TX time and history storage are compared separately.

Each side of the final comparison contains 667,408 first private decodes from 670,935 scored offers, 3,731,735 of 3,801,600 readings reaching the core and 3,148,535 of 3,172,001 regional listener receptions. The same failures remain, including 272 private source overflows in the eight concentrated-speaker runs. These correlated stress populations describe the comparison, not an expected deployment average.

| Resident case, eight paired populations | SR | MR | LR |
|---|---:|---:|---:|
| Residents | 96 | 48 | 24 |
| Private deliveries per tower-hour | 1,150.5 | 94.6 | 34.2 |
| By expiry | 99.79% | 99.33% | 98.68% |
| By 10 seconds | 54.53% | 31.45% | 20.67% |
| Mean original site LoRa TX, s/h | 225.471 | 168.563 | 389.851 |
| Mean packed site LoRa TX, s/h | 225.416 | 168.492 | 390.019 |

### Features worth retaining

These are four-seed screens against the matched reference. Each change was tested separately. Gap repair is distinct from a requested end-to-end receipt. No positive endpoint receipt is simulated here.

| Change | Matched result | Decision |
|---|---|---|
| Remove private gap requests | Resident SR delivery by expiry fell from 99.77% to 90.61% | Retain short address history and repair requests |
| Remove group gap requests | Regional reception fell from 99.28% to 97.62%. Weak listeners fell from 97.55% to 93.74% | Preserve coalesced gap masks and spaced repeats |
| One SR upload per leased beat, no pipeline or blind replay | With four SR speakers, delivery by 10 s fell from 81.13% to 60.36%. Overflows rose from 90 to 310 out of 55,171 offers | Keep three windows and next-beat reconciliation |
| Remove all access leases | Same cohort reached 35.06% by 10 s with 748 overflows | Keep four-beat leases and the existing open positions |
| Fixed 120-second hold | Resident standby-eligible RX fell from 89.31 to 82.98 s/h. LR delivery changed from 98.10% to 97.61% | Keep 90/180 for this comparison |
| Any reverse traffic can extend the hold | RX reached 89.26 s/h and LR delivery 97.24% | Keep same-peer matching |

### Reproduce

The first command screens individual changes with four seeds. The second uses eight seeds at the resident plan, 50% extra private demand and the same resident demand concentrated among four randomly selected SR speakers per site. The third uses four seeds and twelve consecutive missed grants for weak clients every half-hour. It tests visitors, concentrated MR/LR participants and six messages per resident-hour. The other runs use six misses. Identical reference trials shared by screens count once. Add `--save` with separate fresh directories for each invocation or `--read` for replay.

```bash
python3 -B tools/qk_simplify.py --work resident busy few --variants reference table recent fixed120 open single no_group no_private four ack
python3 -B tools/qk_simplify.py --work resident busy few --variants reference eight trim packed --seeds 1710 1711 83171 83172 1953 2492 3781 9440
python3 -B tools/qk_simplify.py --work visitors edge uniform --variants reference eight trim packed ack --burst 12
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
```

The CSV repeats network counters and paired-match counts on each role row. Count them once per workload and variant. The `ack` variant observes byte demand without changing the schedule. `audit_over_rf` counts hypothetical compact overruns before trimming and `audit_trimmed` counts actual history reductions including full grants. The simulation models sizes and selector visibility. The standalone codec tests cover only packed IDs. The same simulated RF error probabilities apply across lengths. No firmware footprint, power draw, physical coverage, clock accuracy or failure-free delivery has been established.
