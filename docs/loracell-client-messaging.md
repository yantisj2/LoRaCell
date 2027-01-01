# LoRaCell 2G (TDMA) · A first messaging client

**Proposal · 31 December 2026.** Start with two people on native LoRaCell
radios and a third who keeps a MeshCore radio and app. Give the first two
a LoRaCell mode in a build of MeshCore Open. Let the third reach them
through one approved gateway contact. This tests whether friends can
migrate one at a time. No internet service is required.

The two paths meet at the site router. Only radios running LoRaCell
firmware participate in scheduled QK-TDMA access.

~~~text
Alice's app ⇄ LoRaCell radio ⇄ tower ⇄ LoRaCell radio ⇄ Ben's app
                                 │
                            site router
                                 │
Cara's app ⇄ MeshCore radio ⇄ Ridge gateway
~~~

## Where compatibility belongs

| Choice | What a user keeps | Decision |
| --- | --- | --- |
| [MeshCore Open](https://github.com/zjs81/meshcore-open) with a LoRaCell connector | Familiar contact list, threads and composer. Requires a modified app and LoRaCell firmware. | First native client. Its [MIT-licensed Flutter source](https://github.com/zjs81/meshcore-open/blob/main/LICENSE) lets us change identity, receipt and retry behavior. |
| An unmodified MeshCore app speaking to a LoRaCell radio | Existing app, new radio firmware | Test on a computer first. Start with one named app and version. A successful connection alone proves little about messaging. |
| An unmodified Meshtastic app speaking to a LoRaCell radio | Existing app, new radio firmware | Defer emulation. The [client API](https://meshtastic.org/docs/development/device/client-api/) expects a configuration exchange, node database and packet behavior. Use a real Meshtastic radio for existing users. |
| [Colorado Mesh Client](https://github.com/Colorado-Mesh/mesh-client) | A desktop app with multiple radio protocols | A later native desktop option. It has a [guide to adding protocols](https://github.com/Colorado-Mesh/mesh-client/blob/main/docs/development/adding-a-protocol.md). |

Choose the first gateway by the radios people already carry. MeshCore is
the default here to keep the first pilot in one app ecosystem. If the
first community uses Meshtastic, swap the gateway order. The native
connector stays the same.

### Why message status drives the choice

In the [saved service trials](loracell-refresh/loracell-service-seeds.csv),
157,203 of 202,536 planned DMs had a receipt back within a minute. By
conversation close, 200,876 did. **43,673 confirmations came after the
first minute** and 1,660 turns remained unconfirmed. A one-minute failure
indicator would invite many unnecessary resends.

These are simulated native messages. The `dynamic / service / plus / range4`
rows cover 416 clients, one radio at each of 24 sites plus one extra at
each of four hubs, star, line and ring, and seeds 61305, 61319, 61330 and
61342. [Scoring](simulator.md) includes all six planned turns, even blocked
replies. The minute starts when each DM is ready. The conversation closes
one hour after its opener. This is a test deadline, independent of how
long a person keeps a chat thread open.

## First conversation

1. Alice and Ben each pair a phone with a LoRaCell radio. Start with
   pre-issued invitations, a trusted network profile and two approved
   contacts. Show pairing and [network admission](loracell-onboarding/findings.md)
   separately. The radio verifies current control, authorization and timing
   before transmitting. A phone connection alone grants no airtime.
2. Alice scans Ben's contact QR code or enters `1207`. Confirm the full
   [home address](loracell-interregion.md) `5/34/1207` on first use.
   Verify the card's registry, home address, enrollment generation and
   endpoint key against the trusted profile and directory. Recheck a
   changed binding. Never recycle a thread into a new owner's inbox.
3. Alice sends `Trail open?` and disconnects her phone. Ben's radio stores
   the DM and returns the receipt even if his phone is asleep. On reconnect,
   Alice sees the result and Ben sees one message. Ben replies `Open until 6`.
4. Cara keeps her existing MeshCore app and radio. After opting in and
   verifying the Ridge gateway, she privately sends it `@1207!42 Trail open?`.
   Ben sees a separate **Via Ridge** thread for `mc/ridge/17`. His reply
   reaches Cara from Ridge as `@1207 Open until 6`. Each new outbound legacy
   DM names the extension. Ridge never guesses from the last reply.
5. When Cara moves to LoRaCell, Ben verifies her new card and starts a
   native thread. Keep the gateway history labeled and close the old route
   by agreement. Never auto-link people by display name.

## Build one native messaging interface

Use a versioned local protocol between app and radio. Start with an
in-process fake and USB serial, then add a distinct LoRaCell Bluetooth LE
service with authenticated pairing. Keep the same operations on both links.
These operations stay local. They do not enlarge scheduled radio frames.

| Operation | Contract |
| --- | --- |
| Connect and sync | Return capabilities, home identity, admission state, byte limits and a durable event cursor. Support resync after a gap. |
| Resolve contact | Expand a short number against verified home context. Return the approved binding or a specific refusal. |
| Submit DM | Persist a phone request ID before sending. The radio atomically records the request, native ID, destination, body and expiry or rejects it. Repeating the request returns the original result. Refuse conflicting reuse. |
| Replay inbox and status | Resume after the last saved cursor. The phone advances it only after committing events. Merge duplicates by stable ID. Two intentional identical texts have different IDs. |
| Submit group post, later | Address one provisioned group. Show acceptance and expiry only. Measure reach per intended listener without generating individual receipts. |

The radio owns scheduling, retries, endpoint keys and a bounded persistent
inbox and outbox. Implement the [receipt rules](qk-delivery.md#what-the-sender-learns).
Show **Queued**, then **Awaiting receipt**. Tower custody can appear in
details. Show **Confirmed by radio** only when the sender verifies the
recipient radio's receipt for that exact DM. A recipient commits the
message and its response together and repeats the saved response on
duplicates. Show **Unconfirmed** at expiry and keep explicit refusals
separate. There is no read indicator.

For the first test use the [gateway model's](../tools/loracell_gateway.py)
1–16 printable UTF-8 body bytes. Show the remaining bytes, preserve
oversize drafts and reject before enqueue. For everyday chat, test 32 and
64 bytes next. Measure the complete protected frames and return traffic
on matched workloads. If splitting is necessary, bound reassembly time
and memory and confirm only the complete message. Keep the bridge at its
advertised limit until both legs support more.

### Test the unmodified app before investing in emulation

Pin one MeshCore Open build and try a host-side [companion protocol](https://github.com/meshcore-dev/MeshCore/blob/main/docs/companion_protocol.md)
adapter against synthetic contacts over loopback TCP. Capture the commands
the [app connector](https://github.com/zjs81/meshcore-open/blob/main/lib/connector/meshcore_connector.dart)
actually sends. Use this mapping for the first test.

| Companion operation | LoRaCell behavior to verify |
| --- | --- |
| `DEVICE_QUERY`, `APP_START`, `GET_CONTACTS` | Return a scoped test identity and approved contacts. Reject radio configuration writes. |
| `SEND_TXT_MSG` → `RESP_CODE_SENT` | Accept plain text into the outbox. Associate the app's expected ACK with exactly one native DM. |
| `PUSH_CODE_MSG_WAITING` → `SYNC_NEXT_MESSAGE` | Drain queued inbound texts into the correct threads after reconnect. |
| `PUSH_CODE_SEND_CONFIRMED` | Emit once on verified native receipt. Check whether the app can still match it after reconnect. |

The [companion firmware](https://github.com/meshcore-dev/MeshCore/blob/main/examples/companion_radio/MyMesh.cpp)
uses a six-byte key prefix for contact messages and distinguishes send
acceptance from later confirmation. The [app retry service](https://github.com/zjs81/meshcore-open/blob/main/lib/services/message_retry_service.dart)
predicts ACK identifiers and manages its own timers.

Try confirmation at 5, 75 and 240 seconds, a lost receipt, reconnect and
two identical sends. Reject ambiguous identities. Keep this as a
version-specific compatibility option only if it passes. Drop it if
the app loses a valid receipt, duplicates a DM, implies unsupported
encryption or requires invented credentials or radio settings. In the
modified app, isolate LoRaCell storage and bypass MeshCore retry, path,
key export and radio configuration code. Reuse just the chat views if
the existing connector is too tightly coupled.

## Reach existing radios

Use one dedicated legacy radio on its existing preset, connected to a local
gateway process and the LoRaCell site router. The native access radio
stays on its schedule. Start with [meshcore_py](https://github.com/meshcore-dev/meshcore_py)
and add [Meshtastic Python](https://github.com/meshtastic/python) on a
separate board when needed. Both feed the same [gateway policy](loracell-gateway.md).
An [opaque tunnel](loracell-migration.md) connects segments of the same
protocol. It cannot deliver a DM to a native contact on its own.

For MeshCore, map a private contact message to the pinned directory
entry. For Meshtastic, accept only [direct text packets](https://github.com/meshtastic/protobufs/blob/master/meshtastic/portnums.proto)
addressed to the gateway. Check [DM protection](https://meshtastic.org/docs/overview/encryption/)
and correlate any return ACK with the expected peer and original packet
using the [packet metadata](https://github.com/meshtastic/protobufs/blob/master/meshtastic/mesh.proto).
Keep a separate internal service ID for each forwarded event.

- **Trust.** Ridge can read and re-send the text. Explain this before
  opt-in. Accept only DMs addressed to Ridge from an approved full key
  with an allowed destination and current enrollment. Revoke stale mappings.
  Leave group forwarding and automatic cross-protocol relays off.
- **Usability.** Give each participant a card with Ridge's verified identity,
  the approved extension and a sample message. On malformed or oversize
  requests from approved peers, return a rate-limited private error. Never
  truncate, forward a partial message or expose a contact directory.
- **Adapter check.** Verify on the pinned firmware that a received event
  resolves to a unique authenticated peer and that a retry can be recognized
  across reconnects. A display name, key prefix alone, node number or text
  match is insufficient. If the stock companion omits required metadata,
  test a gateway-only firmware extension for full peer and message identity.
  Disable the route while identity or retry handling is ambiguous.
- **Status.** Cara's normal checkmark can mean Ridge alone received the DM.
  Ticket `42` requests a separate `LC 42 @1207 received` notice after the
  native receipt reaches Ridge. Only count the report when it returns to
  Cara. In reverse show **Legacy ACK** separately. Neither is native
  end-to-end confirmation. Missing notices leave the outcome unknown.
- **Capacity.** Reserve each requested notice before forwarding, bind it to
  the event, service epoch and endpoint, consume once and expire at 180 s.
  Test 0, 63 and 64 occupied slots. The [mixed simulation](loracell-simulator-verification.md#gateway-notice-capacity)
  can issue a status with no ticket. Require rejection at 64 and preserve
  the archived study.

## Pilot milestones

1. **Offline demo.** Two app instances, two simulated radios, one simulated
   cell and a gateway fixture. Demonstrate the conversation above. Repeat
   with a dropped phone response, full inbox, reboot during custody, stale
   contact and delayed duplicate. Require zero false confirmations,
   misdeliveries and duplicate displays. Withhold every receipt and verify
   that deliveries still occur with zero confirmations.
2. **Authorized bench.** Implement and review enrollment, wire encoding,
   endpoint protection, durable queues and receipt verification first.
   Test two T096 clients and one HTV4 access tower over USB, then with BLE
   busy and phones asleep. Add one gateway and an unchanged legacy client.
   The [two-board bench](two-node-results.md) tested synthetic exchanges.
   It has not validated this messaging path.
3. **Expansion.** Repeat across two sites with a link outage. Record app
   and firmware revisions, seeds for replays, radio placement, planned and
   blocked turns, arrivals, receipts at 10 s, 60 s and close, notice returns
   per request and every failure. Separate host, compiled controller and
   radio results. Qualify longer texts before opening one opt-in group.
   Turn off a failing gateway route while retaining native and local mesh chat.
