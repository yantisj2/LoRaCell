# LoraCell short dialing and inter-region routing

Exploratory QK-TDMA design by Jonathan Yantis. The [offline example](../tools/loracell_interregion.py)
extends the [9-bit peering proposal](loracell-peering.md). It leaves the
existing access schedule, region-local format and frozen v1 comparison
unchanged. No new service is enabled.

## Dialing a person

A sender with home region 5 and home network 34 can use these names.

| Enter | Recipient's permanent name | Initial binary destination |
|---|---|---:|
| `1207` | `5/34/1207` | 2 bytes |
| `17/1207` | `5/17/1207` | 3 bytes |
| `8/17/1207` | `8/17/1207` | 4 bytes |

A saved contact always keeps the full name and the registry it belongs to.
Interpret omissions against the authenticated sender's **home**, including
while visiting another network. Show the expanded name before first contact.
On a visited network use its full name to address a local person outside the
sender's home region. Network and region zero are valid. Client zero is
reserved. Leading zeros do not change a number. A serving alias, radio
number or cell ID is never a dialable client number.

The full address is `(region << 24) | (network << 15) | client` in big-endian
order. Use an authenticated record type or an established session to
determine scope. Do not infer it from leading bits. A pure local exchange
retains the existing format. A visited network reconstructs an abbreviated
name only when it knows the sender's verified home context.

There are 256 region codes, 512 networks in each region and 32,767 usable
home client numbers per network. That is **4,294,836,224 possible identities**
per coordinated registry. Reusing a region code in unrelated registries
does not make them mutually routable. Resolve assignment conflicts before
peering. No online central registry is required for packet forwarding.
The [occupancy](qk-cell-load.md) and [memory](loracell-memory.md) limits
remain independent of this namespace.

## Which bits are worth saving?

| Region / network / client bits | Bytes for full ID | Regions | Networks per region | Home numbers per network |
|---|---:|---:|---:|---:|
| 8 / 9 / 15 | 4 | 256 | 512 | 32,767 |
| 8 / 9 / 13 | 4 | 256 | 512 | 8,191 |
| 8 / 9 / 12 | 4 | 256 | 512 | 4,095 |
| 8 / 9 / 7 | 3 | 256 | 512 | 127 |
| 8 / 5 / 11 | 3 | 256 | 32 | 2,047 |
| 6 / 7 / 11 | 3 | 64 | 128 | 2,047 |

Keep 8 / 9 / 15. The 13-bit version frees two bits for flags only if
another field can actually be eliminated. The 12-bit version misses even
the 4,096-entry expansion target. With 17 bits of region and network,
a three-byte permanent name limits an entire operator to 127 clients.

For an agreed two-byte destination field, test the following split.

| Value | Meaning |
|---|---|
| `0x0001–0x7fff` | Existing home client ID |
| `0x8001–0xffff` | Temporary handle for an already authorized route |
| `0x0000`, `0x8000` | Reserved, reject |

The high bit belongs to the **two-byte form only**. Full three- and
four-byte names may already use it. Peers must agree on the format in
authenticated setup. Existing peers never interpret a new high-bit value
as a local destination. On first contact, include the long destination
in a setup record or a first DM that has room. Try to return the handle
with an existing response. Preserve the distinction between a route
answer and application receipt.

The example issues opaque handles sequentially per authenticated link,
direction and session. The 128 live rows in the cost model are a shared
board budget across scopes. The example tests one scope at a time.
Expired entries release RAM. Their numbers stay retired in that session.
After 32,767 issues, use a fresh authenticated scope before issuing more.
Do the same after any loss of allocation state. Check binding generation,
authorization, expiry and policy even on a hit. A failed lookup cannot
fall back to a client with the low 15 bits of that handle.

## Where to send the first message

1. An access site sends unresolved work to its operator core. A home
   destination is looked up in that operator's binding directory. A client
   can be attached elsewhere even when the caller used a short number.
2. A destination in the current region uses the existing network route.
   For other regions the core has one configured exit with an alternate.
   Existing same-region operators need no new forwarding role.
3. A border gateway matches the eight-bit region. Configure only explicitly
   reachable regions and an authorized primary and alternate for each.
   A gateway inside the destination region then resolves the nine-bit
   network. Its home operator locates the actual client. There is no
   global client directory or per-visitor route announcement.
4. Default to closed. Check sender export, recipient import, service,
   authorized transit and a working reverse path for the receipt. Unknown
   local networks and missing region aggregates stop at the responsible
   gateway. Never bounce a miss between defaults. Bound hops, preserve
   original message IDs, expire work and suppress duplicates on reroute.
5. On success, install short, locally scoped forwarding handles on the
   selected path. A receiving hop looks up the handle using its link,
   direction and session context. It can substitute a different handle
   for the next hop. The original endpoints and receipt lineage stay
   stable. Do not reuse a handle while old packets could be accepted.
   On a miss, reject or resolve again within a bounded setup budget.

These borrow the [aggregation and discard rules of RFC 4632](https://www.rfc-editor.org/rfc/rfc4632.html#section-5.1),
[local labels from RFC 3031](https://www.rfc-editor.org/rfc/rfc3031.html#section-2.2)
and [explicit import and export policy from RFC 8212](https://www.rfc-editor.org/rfc/rfc8212.html#section-3).
No Internet backbone or general-purpose routing daemon is assumed.

A route grants no messaging rights. The [current regional experiment](loracell-routes.md)
allows visitors to communicate with home correspondents. **Ordinary calls
between residents of different operators need a separate opt-in DM policy**
at both ends. Matching endpoint receipts travel with that permission.
Keep transit, multicast, sensor export and priority escalation separately
controlled. No automatic discovery flood, region-wide chat or sensor relay.

## Roaming without route churn

When `5/34/1207` visits `8/17`, the host checks capacity and discovers
the local cell normally. After fresh authenticated admission the home
operator records a time-limited binding to the new serving network. The
host assigns a local alias and remembers the full home identity. The home
credential stays at home. A handoff within the host network usually
changes only its internal serving cell record. Refresh authenticated
authority when the serving context changes.

Initially forward inbound messages via the home operator. This can add a
detour, but only the host and home need the current binding. Fence the old
generation before confirming a new one. On moves, revocation or expiry,
reject stale handles and resolve again. If home is unreachable, suspend
new roaming admissions. Keep residents on their existing schedules.
A broken route may use an authorized alternate once new context is
established. Only the destination client's receipt confirms a DM.
Apply the existing seat, concurrency and backoff limits to pending
admissions as well as active ones.

## Cost on the HTV4

Use a 16-byte route including both next hops, a 64-byte policy allowance
per remote region on a gateway and 128 active contexts at 32 bytes each.
The context size is a proposed allowance for compact IDs, generation,
expiry, policy references and next-hop handles. Reserve separate capacity
for replies and existing conversations. Decline or defer new work when
full. Actual sizes, handle turnover and policy fit need measurement.

| Role | Incremental PSRAM |
|---|---:|
| Access site using its existing default | No region routing table |
| Ordinary core with a default pair and 128 contexts | 4,112 B |
| Border with 255 remote regions and 128 contexts | 24,496 B |
| Flat comparison with 131,071 other network routes alone | 2,097,136 B |
| Flat comparison including 64 B policy per network | 10,485,680 B |

The core and border figures are alternatives above the same existing
regional budget. With 32 routed cells, 2,048 home registrations, all 512
network prefixes and eight physical links, the projected PSRAM totals
are 1,078.18 and 1,098.09 KiB respectively. Adding a direct radio neighbor
can cost another 25 KiB plus scheduled airtime. The estimates exclude new
credential stores, policy exceptions, code and extra queues. A 128-entry
context cap is independent of the 128 visitor binding allowance. A shared
gateway can run out of contexts well before exhausting its region table.

## What costs RF airtime

* Local grants, sensor reports, group pages and ordinary local DMs gain
  no prefix or periodic advertisement. Keep provisioning changes on the
  operator side. Batch updates on existing links or distribute them offline.
* For a setup object with a two-byte local ID in 48 bytes, expanding to
  three or four ID bytes gives 49 or 50 bytes if the discriminator already
  fits. The [repository airtime model](../tools/qk_cell.py) gives 52.352 ms
  at SF8 for all three lengths. At SF9 the times are 92.416, 98.560 and
  98.560 ms. At SF10 they are 172.544, 172.544 and 184.832 ms. Symbol
  rounding alone does not prove the parser or the grant allows a longer record.
* A 216-byte backhaul parcel leaves 192 bytes after its 24-byte envelope.
  Four 48-byte objects fit. Even one 49-byte object alongside three 48-byte
  objects overflows. Budget an extended setup separately or give up two
  payload bytes on a cold first contact. Keep subsequent data and receipts
  at their existing sizes by fitting handles into the current routing fields.
  Never shorten authentication tags for addressing space.
* A short number is a user convenience. The binary scope and reusable
  context produce the savings. A new authorization, remote lookup, first
  binding, route repair, additional LoRa hop or cache miss can still take
  airtime. Rate-limit this work against spare backhaul capacity. There is
  no measured inter-region throughput or latency result yet.

### Backhaul packing sensitivity

Assume the address is the only part changing and a reference object
already includes a two-byte destination. These are SF9 estimates for
full homogeneous batches, including the 24-byte parcel envelope.

| Object bytes | Items | Parcel bytes | RF time | RF time per item |
|---:|---:|---:|---:|---:|
| 47 | 4 | 212 | 319.744 ms | 79.936 ms |
| 48 | 4 | 216 | 325.888 ms | 81.472 ms |
| 49 | 3 | 171 | 264.448 ms | 88.149 ms |
| 50 | 3 | 174 | 264.448 ms | 88.149 ms |

A one-byte handle in place of two would save only 1.89% RF time in
the full four-item case. It would add no fifth position. A fifth item
needs an average of at most 38.4 bytes. A first contact may instead
fit with shorter work already queued. For example, 50 + 46 + 48 + 48
uses exactly 192 bytes. This is arithmetic for a future variable-length
packer, conditional on including all length and security fields. The
current simulator charges fixed record sizes. Do not wait for a perfect
batch, displace a due receipt, or assume variable lengths are implemented.

## Verify the proposal

Run these checks from the repository root with Python 3.11 and the
standard library.

```sh
python3.11 -B tools/loracell_interregion.py
python3.11 -B -m unittest discover -s tools -p 'test_loracell_interregion*.py'
```

The tests check every region/network combination, malformed names,
fallback choice, denied routes, stale contexts, record sizing and timing.
Path authorization, trusted session state and generation checks are inputs.
The example does not implement authentication, wire serialization of
control records, route establishment, failure detection or a network traffic
simulation. No firmware or hardware operation is involved.

© 2026 Jonathan Yantis. MIT.
