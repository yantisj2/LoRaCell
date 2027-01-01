# Location sharing in the simulator

[Diagnostics](diagnostics.md) · [Virtual clients](virtual-clients.md) · [Source](../../tools/loracell_location.py)

The installed field images do not collect client coordinates. This study uses synthetic fixes with arrival times from the 24-site simulator. It models an optional capability at each tower and stays outside the published service comparisons.

## Two permissions

The tower cache defaults to enabled with **100 entries per physical site** shared across radios. A device must have a usable position and opt in. The sender must separately request a location attachment and policy must permit the recipient. A tower may provide that attachment beside the message, preserving the original fix time. It never edits the sender’s protected message or claims the sender signed a tower-generated attachment. Missing, stale or disallowed data leaves the message alone. Group distribution and export to peers require separate policy.

A location upload adds eight bytes when space permits. A mode byte and a ten-second age rounded up accompany two 24-bit coordinates. The spacing of coordinate codes is about 1.2 m in latitude and up to 2.4 m in longitude. GNSS accuracy is independent of that encoding. The proposed attachment adds ten bytes for coordinates and absolute observation time. These are modeled incremental sizes within an existing authenticated context. No new production packet type has been allocated.

The cache uses the full home address and checks the current admission epoch. Authenticated revocation deletes the row. Expired entries are removed before least-recently-used eviction. Ordinary reads never refresh a fix. A restart begins empty. A serving change must invalidate the previous binding and solicit a new fix on the next eligible uplink. The controller must check the current authenticated binding before accepting any update. This model does not implement over-the-air revocation propagation. A revoked client can still have an unexpired observation at an unreachable former tower, which must not authorize a new attachment.

The packed record budget is 24 bytes including address, epoch, observation time, fix and last-use time. One hundred records require 2,400 bytes before indexing and alignment overhead. That is a design estimate. It is not allocated on the test radios.

## When to send

Send the initial fix on an existing uplink. The default stationary refresh period is one hour, with a three-hour expiry. Choose 15 minutes when freshness matters. Moving clients can refresh after 30 seconds and observations expire at 60 seconds. These are minimum intervals between successful observations. They do not wake an idle device. A device changing from stationary to mobile should invalidate the old mode and send a fresh fix as soon as a suitable slot exists. Movement transitions and GNSS acquisition time are outside this experiment.

| Busy traffic, six two-hour trials | Eligible requests served | Fix uploads | Extra client RF across network per hour |
|---|---:|---:|---:|
| Sharing disabled | 0/7,092 | 0 | 0 s |
| Only eligible DM uplinks | 6,976/7,092 | 6,480 | 6.64 s |
| Hourly stationary | 7,022/7,092 | 11,713 | 8.06 s |
| Every 15 minutes stationary | 7,022/7,092 | 21,373 | 13.83 s |
| Every available uplink | 7,027/7,092 | 102,527 | 79.32 s |
| Hourly with only 25% spare room | 6,669/7,092 | 6,577 | 4.59 s |

Of 9,716 requests, 2,624 involved clients without a fix source or permission. The hourly policy supplied 6,389/6,399 stationary and 633/693 moving requests. Of 7,022 attachments, 6,582 reused a prior fix. Across the 24 sites, sending attachments on modeled paths added another 19.65 RF seconds per hour. The largest single-site increment for access and attachments together was 5.31 s/h. The worst trial’s 95th percentile age fell from 3,390 s to 860 s at 15 minutes. Under light traffic the hourly policy supplied 562/567 eligible requests. A client that sends nothing may have no cached fix.

Peak occupancy was 38 entries across the two workloads. A separate fixed population test uses all willing stationary devices and uniformly random attachment requests. The 100-entry cache supplied 8,000/8,000 requests at 100 clients, 8,051/10,240 at 128 and 8,091/16,000 at 200. The cap bounds memory, not registration. A tower that needs up-to-date moving positions should offer space in the originating message before increasing cache size.

## Tower maps

Use a single announcement per site after boot and first valid fix. Disseminate on the authenticated network, keeping the public discovery hint unchanged. Each origin follows a shortest-path tree using existing regional routes. A receiving tower replaces older versions by source. Intermediaries preserve the origin time. Every two minutes the serving tower can offer a rotating group of six entries to listening clients. The four pages cover 24 sites. A page contains a 24-byte envelope and up to six ten-byte entries for site, mode, coordinates and age. A network prefix is implicit. Clients never acknowledge a map page.

| Policy across six cold starts | Neighbor entries at 5 min | Full maps at 15 min | At 30 min | At 60 min | Peak site RF s/h |
|---|---:|---:|---:|---:|---:|
| One turn, staggered refresh | 271/280 | 567 | 1,264 | 2,342 | 24.11 |
| Two turns, batched | 280/280 | 1,957 | 2,485 | 2,496 | 17.29 |
| Two turns, half unavailable | 280/280 | 227 | 1,463 | 2,367 | 14.08 |
| Four turns, one-minute pages | 280/280 | 2,493 | 2,496 | 2,496 | 21.98 |
| Two turns, hourly, four-minute pages | 280/280 | 279 | 2,102 | 2,485 | 9.30 |

There were 2,496 simulated client maps. The batched plan repeats boot information once at two minutes, aligns origin refresh every 30 minutes for packing and permits one failed-hop repair using assumed existing link feedback. The turns are ceilings on spare opportunities within a ten-second beat, never guaranteed allocations. A site cannot use the same backhaul turn for two operations. The access page is a separate later turn. With two turns, the busiest site reserved up to 24.96 s/h including receive time and 30 ms guards. This simulation assumes 5% random backhaul loss, 10% independent missed client pages and optional loss of half of spare opportunities. It gives boot its first local transmission. It does not model RF collisions between nonadjacent sites, actual synchronized client wake windows, or a regulatory channel plan. Sites that never acquire a fix cannot populate their own record. Only sites with a fix are modeled here.

## Reproduce

~~~sh
python3.11 -B tools/loracell_location.py --workers 3 \
  --graphs ring star line --levels eighth plus --seeds 61305 61306
~~~

The two- and three-worker reruns produced byte-identical JSON. The access study replays first successful source-tower arrivals from the 28-radio recovery model with the existing [ordered repair rule](../../tools/loracell_repair_order.py) and independent random streams per client. Each run has 416 users, 40 offered sensor samples per client-hour over two scored hours, and dynamic DM traffic. It assumes 80% client consent, 90% position capability, 10% mobile, 98% fix availability, 10% of received DMs requesting attachment and usually 80% packet headroom. A hit means a tower could supply a permitted observation at the source. It does not measure receipt of the attachment. The marginal airtime estimates use SF9 and the repository RF function with 40-byte readings, 64-byte access messages and 80-byte routed packets. No lost-packet retries or fragmentation are included. These are additional airtime estimates on a fixed traffic trace. The model does not re-run delivery queues with lengthened packets or establish unchanged DM and sensor reliability.

© 2026 Jonathan Yantis. MIT text and code. Original simulation tables CC BY 4.0.
