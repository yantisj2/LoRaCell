# LoRaCell 2G (TDMA) · Dedicated ATAK service

**Give ATAK a dedicated service on LoRaCell's scheduled network.** Reserve
airtime in both directions, admit crews by route and keep separate queues
for positions and messages. MeshCore and Meshtastic users keep their radios
and channels. They can continue talking locally if the TAK service stops.

Start with **two six-person crews and one dispatch desk**. Each crew sees
its own members. Both crews and dispatch see the two leaders. Offer all
twelve positions at the desk only when both field links can carry them at
peak load. The [capacity check](loracell-atak-budget.md) measures spare
space in LC simulations. ATAK interoperability, delivery under the added
load and radio coexistence remain untested.

## What a crew would do

Before departure, load the offline map and incident roster, pair the radio,
verify a fresh fix and exchange a check-in with dispatch. Aim to keep the
phone in a pocket between stops. At a junction, the leader shares a point
and sends `At junction`. Dispatch sees the fix time and accuracy, sends
`Use east trail` directly to the leader and waits for a separate `Copy`.
The team can still use voice if that reply never comes.

These priorities come from [Colorado's report on Mesa County search and
rescue](https://cofiretech.gov/wp-content/uploads/tak-use-for-search-and-rescue.pdf).
Dispatchers noticed two-minute gaps in tracking. Crews shared waypoints,
asked dispatch to place points for them and encountered screen-lock and
pairing problems. This is one field example on other equipment. Validate
the proposed rates with local crews before committing to them.

| User action | What crosses LC | What the user sees |
|---|---|---|
| Walk, stop or resume | Send the latest valid position every 30 s moving or 60 s stopped. Stagger users across ten-second beats. On resuming, use the next eligible turn instead of waiting for the stationary interval. | Show fix age and accuracy. Mark stale at the source expiry or 120 s after the fix, whichever comes first. Distinguish lost GPS from lost contact when known. |
| Send a short GeoChat DM or check in | One addressed message with a stable ID, an expiry and a reserved return path. Start with presets and up to 16 UTF-8 bytes of text. | Show queued, awaiting receipt, confirmed by the named endpoint, refused or unconfirmed at expiry. Preserve oversized drafts and explain the limit. |
| Ask for help or cancel a request | Send a priority message to the assigned desk with the latest valid coordinates and fix time if available. Give the cancellation a newer revision of the same request. | Show whether the desk has stored it and whether a dispatcher has replied. Warn immediately if the route is unavailable. Keep the independent emergency procedure visible throughout. |
| Share a point or team update | Multicast once per subscribed cell, with one bounded repeat for a point or team post. Give points an owner, ID, revision, expiry and deletion record. | Group delivery is best effort. For a required response, contact each responsible lead directly. A late update cannot resurrect a deleted point. |
| Review a track or exchange files | Record detailed tracks locally by consent. Preload maps, routes and packages. Transfer history and imagery over approved Wi-Fi or IP. | Show gaps. A line between widely spaced fixes cannot establish that an area was searched. |

These intervals assume travel on foot. A vehicle at 50 km/h moves about
417 m between 30-second fixes, before delivery delay. Keep faster vehicle
tracking on IP where available. Test a ten-second LC interval for one
selected vehicle only after reserving the extra four updates per minute
on every affected link.

## Connect ATAK and keep the mesh independent

1. **Phone.** Try stock ATAK-CIV with a LoRaCell companion exposing a
   mutually authenticated, loopback-only TAK connection on its own port.
   [Meshtastic's local server](https://meshtastic.org/docs/software/android/user/tak/#local-tak-server)
   is a precedent for this interface. Import a per-device connection profile.
   Put LC admission, radio status, sharing controls and receipts in the
   companion. Test the actual map and GeoChat behavior on a pinned ATAK
   build. Use an ATAK plugin if critical stale or send-failure indications
   cannot be made visible reliably.
2. **Radio.** Use the [proposed native client interface](loracell-client-messaging.md)
   over USB first, then authenticated BLE. Give the radio responsibility
   for timing, durable queues and retries while the phone sleeps. Without
   a new authorized fix, let the position age. Report phone pairing, LC
   access and the last successful dispatch exchange independently.
3. **Sites.** Give TAK its own service ID, incident subscriptions, bounded
   queues and reservations on LC. A tower broadcasts one local update to
   authorized listeners. Forward a single copy per shared link and split
   only at branches. At the hub, one enrolled dispatch endpoint serves
   authorized consoles on a private LAN. An optional [TAK Server](https://github.com/TAK-Product-Center/Server)
   connects there. Local crew traffic can continue without internet or a
   reachable desk while the cell still has valid timing and authority.
4. **Existing mesh users.** Leave automatic bridging off. If requested,
   let an approved contact exchange short check-ins through a
   [dedicated gateway radio](loracell-gateway.md) on its existing preset.
   Label the gateway as a trusted reader. Keep tracks, rosters, help
   requests and general chat off that bridge. A mesh ACK covers its own
   leg. Check channel overlap and receiver desensitization with both
   networks busy, even on separate boards.

### Keep one identity and one current position

Translate approved [Cursor on Target (CoT) events](https://github.com/deptofdefense/AndroidTacticalAssaultKit-CIV/blob/main/takproto/README.md)
into compact LC records at the phone and desk. Keep XML, server traffic
and discovery on IP. Bind the TAK UID to a verified
[LC home identity](loracell-interregion.md), enrollment generation,
endpoint key, incident, role and expiry. A callsign is a label.

Encrypt each position once for its authorized group. Leaders publish
to the incident group. Others publish to their own crew, which includes
dispatch only in the full tracking profile. Require consent to widen
sharing. Change group keys when membership changes, expire access at
checkout and purge data on the agreed schedule. Keep coordinates and
message bodies out of operational metrics.

Test a 16-byte position body with two 32-bit coordinates, four bytes of
fix time, two of sequence, one of accuracy and one of validity in seconds
from the fix. Bind source, generation, type and audience in the
protected context. Reconstruct the [CoT time and stale fields](https://github.com/deptofdefense/AndroidTacticalAssaultKit-CIV/blob/main/takproto/cotevent.proto)
conservatively. Never turn a send timestamp into evidence of a fresh GPS
fix. Represent unknown values explicitly. Measure the entire authenticated
frame before accepting the byte budget. Reject unsupported events visibly.

Keep only the newest unsent fix per source and audience. Use the next
fix to recover from a loss. Suppress per-listener receipts and chat-style
repair requests for positions. Never edit a parcel already in custody.
Discard expired or older fixes on arrival.
Carry the same identity and pending message IDs through an authorized
[handoff](loracell-mobility/findings.md). Recheck group rights at the new
cell. On reconnect, sync current positions and unexpired point revisions,
including deletions. Deduplicate by origin, generation and event ID across
LC and IP. Disable any route that cannot suppress echoes.

## Reserve the busy minute

Test two short-range cells, each with one crew, linked to the same hub.
Four moving members including the leader and two stationary members
generate **ten fixes a minute per cell**. Each field tower needs ten
client uploads and twelve downlink records per minute, including two
fixes from the other leader. The link to the hub (the feeder) carries two
updates in each direction for leader tracking. Full dispatch tracking
raises the upstream demand to ten, or twelve if everyone moves.

The [feeder check](loracell-atak-budget.md) found space for ten upstream
records in **891 of 960 busy site-minutes**. Two upstream records fit in
all 960, but two downstream records fell short once. This makes spare
airtime a poor basis for a service commitment.

- **Book the path.** For the all-moving case, test two position uploads
  and up to three position downlinks per cell per beat. Reserve a leader
  record each way every three beats. For full dispatch, reserve two
  upstream records per beat including the leader. Separately test one
  protected message and one return opportunity per beat in each cell,
  with matching feeder space. Budget retries and control on every hop.
  Admit only if the calendar fits, including any promised detour.
- **Plan for check-in.** Six check-ins at one per beat use all six
  opportunities in a minute before any retries. During a planned shift
  change, test two per beat for the first three beats, with matching
  returns. Temporarily defer non-leader positions to make room. Count
  the resulting gaps against the freshness target.
- **Protect ordinary service.** Preserve timing, grants, critical reports,
  existing receipts and committed service budgets. Within TAK, serve
  help requests, cancellations and receipts first. Protect the leader
  cadence, then schedule DMs, other fixes and group posts fairly by crew.
  Bound priority use per sender. Lend unused turns only until the next
  reservation. Never flood the mesh to clear a backlog.
- **When capacity falls**, stop optional repeats, suspend full dispatch
  tracking and tell dispatch which tracks are no longer shared. Continue
  sending individual help requests even in the reduced profile.
  Refuse additional crews if the minimum cannot fit. If the feeder is
  congested, test a paired link upgrade there. If local access fills
  first, test a dedicated access radio at that field site.

## What counts as reliable

In the [saved busy LC trials](loracell-refresh/loracell-service-seeds.csv),
66,533 of 76,323 regional listener deliveries arrived within a minute,
yet only **81 of 741 posts** reached all 103 listeners by then. Of 202,536
planned DMs, 157,203 returned a receipt in 60 seconds and 200,876 by the
deadline one hour from the first DM. Blocked replies count as misses.
Three of twelve runs fell short of 99% by close.
These are ordinary simulated messages with shifting demand, 416 clients,
24 sites plus a second radio at each of four hubs, star, line and ring,
and seeds 61305, 61319, 61330 and 61342.

Count a [confirmation](qk-delivery.md#what-the-sender-learns) only when
the sender verifies the named recipient endpoint's receipt for the exact
message after durable acceptance. For a desk address, say **Stored at
dispatch**. A human response is a separate event. Persist the message
and receipt together. Retry with the same ID on a bounded schedule and
return the saved receipt on duplicates. Losing every receipt must produce
zero confirmations even if every message arrived.

The pilot hub is a single point of failure. On a cut, show **Local only**
and retain unexpired messages within the queue limit. Refuse new messages
visibly if the queue fills. For a second district, provision a named
backup desk on an independent route and test losing the primary hub.
Show which desk answered. A backup receipt cannot confirm delivery to
the original desk. Keep the service supplementary to voice.

### Proposed pilot gates

| Test | Pass condition to try in each intact run |
|---|---|
| Position freshness | At least 95% of moving track time at each intended viewer has a valid fix no older than 60 s. At least 99% of all subscribed time has a non-stale fix. Fix the intended audience before each run. Count missing fixes, profile reductions and disconnected phones. |
| Addressed traffic | At least 95% confirmed by 60 s and 99% by 180 s of readiness. Expire pilot DMs at 180 s. Include refusals and every planned turn, even blocked replies. Report help requests and human response times separately. |
| Team posts and points | At least 95% of intended listeners by 60 s and 90% of posts reaching everyone by 180 s. Count missed uploads. Check display on the phone separately from radio reception. |
| Coexistence | Against the same run with TAK off, no extra critical report misses by 180 s and at most one percentage point loss in ordinary DM proof by 60 s, group reach by 60 s and sensor collection under 180 s. Apply the same margin to local mesh delivery by 60 s with matched traffic. |
| Integrity, including failures | Zero false confirmations, unauthorized exports, duplicate displays or stale fixes shown as current. |

Start with synthetic CoT round trips and two simulated radios. Then use
the [two field sites and four seeds](loracell-atak-budget.md). Hold
ordinary traffic fixed with TAK off, leader tracking and full tracking.
Replay the same movement and messaging in both TAK runs. Start each
hour with twelve simultaneous check-ins, then schedule one six-turn
conversation per crew and a burst of three shared points. Trigger a help
request during the burst. Test both crews entering one cell, phone
disconnection, reboot, a 15-minute link cut and a returning IP path.

Report losses during the cut and time to recover separately, retaining
all failures in totals. Show the worst crew and seed. Keep [Python,
compiled controller and authorized radio tests](loracell-simulator-verification.md)
separate. Measure screen-off battery life and collect anonymous counts
of fix intervals, message lengths, burst sizes and needed recipients
in a crew exercise. Use those counts to revise the workload before
offering the service.
