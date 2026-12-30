# Client receipts and sensor subscriptions

Offline QK cell proposal · Jonathan Yantis · MIT

**Make a recipient receipt optional for a one-time message. For a live sensor feed, send the newest reading and the preceding reading together.** With three 32-member groups, one update per group every nine minutes and ten confirmed messages per hour in each direction, the model returned 11,315 of 11,457 requested receipts. Subscribers received 87.47% of sample opportunities immediately and 98.37% by the next update. The second chance costs 16 bytes per update regardless of the number of subscribers.

This study uses the [shared fallback layout and routing rules](qk-sharing.md) and [original downlink positions](qk-cell.md#downstream-and-peer-messages). It assumes two independently PPS-backed cells, available IP transport and admitted endpoints. It tests capacity after the originating tower has stored the data. A complete RF path has additional losses.

## What the sender learns

| State | Evidence | Action |
|---|---|---|
| Queued locally | Durable client outbox | Hold the same message ID through retries and moves. |
| In tower custody | Signed receipt page advances the source lane | Release the lane. Keep a pending receipt record if requested. |
| Received by destination | Destination has verified and durably recorded the complete message | Save the response in the same transaction. Duplicate deliveries reproduce the saved response. |
| Receipt verified by sender | Sender validates the return object under the endpoint receipt key | Mark delivered. A separate application result is needed for read, acted upon or rejected. |
| Deadline passed without a valid receipt | Delivery remains unknown | Report uncertainty. Reconcile by ID. Never silently resend a command as a new action. |

1. Request a receipt in the original encrypted flags. Identify a message by stable endpoint pair, key generation and durable message counter. Carry a compact reference using an established route handle and counter. Store the original digest and deadline at both ends. Preserve deduplication state through restarts, route changes and the entire replay/retention horizon. Receipt-required messages cannot enter the replaceable telemetry queue.
2. On first complete delivery, the destination verifies the endpoint envelope and commits an inbox entry and receipt. For a side effect, require an idempotent handler or an atomic application transaction using the same ID. On duplicate, return the stored response. Never promise exactly-once execution across an external actuator failure.
3. The client sends its receipt in an ordinary reserved uplink after the control beat. Use available space, otherwise give it the next eligible lane ahead of fresh telemetry. The serving tower ACKs custody with the usual lane bit. Route the receipt to the origin's **current** serving cell, which delivers it as a private downlink. An authenticated short link echo can suppress further copies. The receipt itself never requests an application receipt.
4. The sender verifies the reference, original digest, status, both endpoints, key generation and direction. Use a distinct receipt key, a durable unique receipt nonce and a full 16 B tag. Cache a sealed receipt verbatim for retries, with a fresh link wrapper on every send. A symmetric receipt is evidence to the sender under the shared endpoint key. It offers no third-party nonrepudiation. A rejection must be distinguished from successful delivery.

The model budgets a 64 B data downlink for a 16 B message and a 48 B receipt in each RF direction. The latter fits an 8 B reference/status, 16 B endpoint tag, 8 B link header and 16 B link tag. Session context supplies the full identities. The digest can be authenticated as associated data because the sender already has the original. Receipt key establishment, counter recovery and exact field allocation require a reviewed wire specification. Do not use the cell-wide key for endpoint receipts.

This separation follows the [CoAP distinction between confirmation and response](https://www.rfc-editor.org/rfc/rfc7252.html#section-5.2). A compact tower-only acknowledgement can use a lease-scoped token in a subsequent protected uplink if the application trusts the tower. A peer receipt costs real reverse traffic. On an RF trunk reserve **two routed records** per requested transaction before link retries, one forward and one return. Ten confirmed messages per hour each way add ten reverse records/hour/direction to the one-way backhaul study.

## Three subscription groups

Start with three fixed local handles. Bind each to an authorized publisher or fixed field list, schema, maximum sample age, cadence, group generation and geographic scope. Include a source sequence and age in the application schema. Numbers below assume a 16 B reading inclusive of any source metadata.

- **Join.** A client requests a three-bit subscription mask and generation in a protected regular uplink. Persist it per stable identity. Check the publisher and subscriber allowlists separately. Confirm by individual encrypted downlink with a random group traffic key, generation, validity and stream descriptor. A grant for one 32 B key and up to 32 B of metadata fits an 88 B downlink. Loss triggers idempotent refresh. A mask by itself grants no access.
- **Send.** A sensor uploads once to its tower or via a receiver. The tower verifies the publisher and exports one copy per interested remote cell. That cell fans out once, irrespective of listener count. Keep the latest two readings locally, expire stale data and signal gaps. Transmit a 56 B update with 8 B stream control, two 16 B readings and a 16 B group AEAD tag. Mark absent history explicitly. A missed update can be recovered one period late. Two consecutive losses may leave a gap.
- **Authenticate the tower.** A member knows the group encryption key. Bind one exact ciphertext, tag, group, generation and transmission context into the tower-signed page with a 32 B SHA-256 commitment. Require a matching fresh page before accepting a group packet. Finalize the packet before signing. Use separate keys by tower, group, direction and generation, with unique nonces per opportunity. This is tower-mediated publication. For sensor-to-subscriber secrecy from towers, carry an opaque publisher envelope and reprice the packet. The 56 B case trusts the publishing and serving towers.
- **Schedule.** Use the six spare bits in the page's selector area for one fallback expansion flag, two group bits including none, and a three-bit downlink position. The existing position selector supplies the PHY. A group recipient replaces one unicast selector without consuming a client ID. A wide page grows from 200 to 232 B when active, adding 24.576 ms to the charge. Debit that from the 240 ms optional allowance. A 56 B update plus commitment costs 66.896 ms at SF7 or 139.280 ms at SF9. A single 48 B SF8 grant still fits with either. Five grants displace the feed. No additional timing beacon or receipt bitmap is needed.
- **Rate.** Rotate SF7, SF7, SF9 once across three epochs. Group subscribers must meet the chosen downlink margin. A far member can require a slower group, a separate rendition or individual catch-up. Budget each rendition. Change cadence by authenticated plan, including the maximum allowed age, before relying on slower streams. A nine-minute group is a low-rate stream.
- **Feedback.** Subscribers never ACK every update. At 20 broadcasts/hour and 32 listeners, that policy could require 640 return indications/hour per tower. A sampled alternative assigns two rotating listeners per update to piggyback a recent sequence and loss mask, at most 40 indications/hour. Use these as statistics. Bound explicit gap requests to one per subscriber per reporting window and suppress duplicate repairs at the tower. A needed archival sample goes through reliable unicast. For an alarm needing individual receipts, freeze the intended recipient list and budget private replies, including missing members. A group transmission cannot prove everyone received it.
- **Leave or roam.** The new tower checks membership during fresh admission and issues its own keys. Route only subscriptions with a live listener. Revoke by retiring the old key, pausing confidential updates if needed and individually distributing replacements to remaining members before resuming. In a strict backward-secrecy group, rekey on join too. At 32 members, individual 88 B SF7 updates cost 1.797 charged seconds and at least eight three-minute epochs under the 240 ms ceiling, before other traffic or retries. Stage planned rotations. Frequent membership churn warrants a separate key distribution study.

The design draws on [wireless multicast reliability and rate tradeoffs](https://www.rfc-editor.org/rfc/rfc9119.html#section-3.1), [selective loss reporting](https://www.rfc-editor.org/rfc/rfc5740.html) and [group key management](https://www.rfc-editor.org/rfc/rfc4046.html). These are design precedents. The experiments below use redundant readings without feedback-driven repairs or membership traffic.

## Downlink budget under load

Each row includes both cells for 24 independent 24-hour runs with seed 1710. Rates are per tower per hour. Receipt percentage uses all requested messages. P95 measures successful returns from the originating custody epoch. Sample coverage counts every scheduled update times every subscriber, including preemptions. The second coverage number includes the previous reading in a 56 B packet. A slower cadence produces fewer samples.

| Messages / grants | Receipts requested | Group bytes / period | Delivered to client | Receipt returned | P95 | Subscriber coverage now / by next update |
|---|---:|---|---:|---:|---:|---:|
| 10 / 2 | 100% | Off | 99.61% | 98.85% | 15 min | — |
| 10 / 2 | 100% | 40 / 9 min | 99.56% | 98.77% | 18 min | 87.47% / 87.47% |
| **10 / 2** | **100%** | **56 / 9 min** | **99.53%** | **98.76%** | **18 min** | **87.47% / 98.37%** |
| 10 / 20 | 100% | 56 / 9 min | 99.23% | 97.19% | 24 min | 84.96% / 97.56% |
| 30 / 2 | 25% | 56 / 9 min | 99.38% | 98.37% | 18 min | 87.47% / 98.37% |
| 30 / 2 | 100% | 56 / 9 min | 96.77% | 88.77% | 27 min | 87.47% / 98.37% |
| 30 / 2 | 100% | 56 / 18 min | 99.21% | 97.39% | 21 min | 87.42% / 98.30% |
| 30 / 2 | 100% | 88 / 9 min | 92.45% | 74.24% | 27 min | 84.55% / 84.55% |
| 30 / 20 | 100% | 56 / 9 min | 82.98% | 54.11% | 27 min | 84.81% / 97.48% |

The recommended row had **11,403 recipients**, 11,401 receipt objects reaching their first tower and 11,315 reaching the sender. Of the remaining 142 requests, 73 expired and 69 were pending at the cutoff. There were 12,582 client receipt uplinks, 13,904 return downlinks and 12,450 terminal echo attempts. Six duplicate data arrivals and 1,135 duplicate returns produced no duplicate application events in the model. Of 737,280 subscriber opportunities, 644,870 succeeded immediately and 80,361 were recovered. Only 612 of 23,038 transmitted updates reached all 32 members on the first try. The check seed gave 98.92% sender receipts and 98.35% subscriber coverage after recovery.

**Admit confirmed traffic separately.** Start near ten per hour per direction, with group service as above and a light grant queue. At 30 messages/hour, reserving receipts for a quarter of them preserved service. Under rising load slow the feeds within their declared freshness policy or reject additional confirmed work explicitly. Favoring all messages over the 88 B streams at 30/hour and two grants/hour raised receipt returns to 98.59% but cut immediate subscriber coverage to 37.46%.

### Experiment boundaries

Run [the delivery model](../tools/qk_delivery.py) using Python 3.9+ with `python3 -B tools/qk_delivery.py` and repeat with `--seed 83171`. Results and derived datasets are CC BY 4.0, Jonathan Yantis. Each run covers 126 cases.

- Each cell offers independent Poisson traffic. Grants consume the first charge, up to five records per batch. One group is due in epochs 0, 1 and 2 of each three- or six-epoch cycle. Remaining private messages use the five original positions, oldest first with return legs winning ties. All share 240 ms including page expansion. Grant arrivals represent airtime demand. Grant loss, group key pushes, publisher uplinks and membership churn are separate costs.
- A private downlink succeeds with probability 0.95 × 0.94 including page reception. A multicast also faces 2% common loss per update with the remaining losses independent per subscriber. Each private leg has up to three copies spaced at least three epochs apart. After delivery the destination has up to three available reply opportunities at 90% success each. A duplicate can rearm them. The final echo is attempted once per received copy. Echo loss can cause a duplicate return. Jobs expire after ten epochs, with no drain or credit for later proof.
- The two towers stage each routed leg at the next epoch over uncongested IP. Private clients use SF5 or SF7, with spare uplink capacity and effective loss probabilities. The study omits uplink queue contention, repeated signed-page outages, detailed slot eligibility and correlated link fading. SF8/9 message sources need fragmentation or regrant for a 40 B inner object. A 24 B receipt fits the SF8 application space but needs fragmentation or regrant at SF9. Test such paths separately. The receipt numbers cannot be combined directly with the separate RF trunk or fallback percentages.
