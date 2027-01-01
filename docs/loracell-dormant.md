# Dormant sensor capacity on the HTV4 R2

**Use staggered 4/6 service and a limit of 2,048 dormant assignments per access radio.** Keep the two SD directory copies on separate Wi-Fi controller boards. In the modeled 24-site network the largest standard roster was 1,556, even with all 32,767 local IDs assigned. Leave room in the address space for growth in an operational network. The upper endpoint is a stress case.

[Simulator guide](simulator.md) · [Directory policy](loracell-core/findings.md) · [Feeder calendar](loracell-booked/findings.md) · [Slot lookup](../tools/loracell_r2/dormant.c) · [Study](../tools/loracell_dormant/run.py)

The [new role-based controller](loracell-pools.md) enforces the 2,048 limit. The larger cluster below is a historical stress case. Omit `--historical` to run only the current design limits.

## Memory comes first

The pressure model starts with [the 192-entry R2 budget](../tools/loracell_r2_report.py), Wi-Fi 6 RX / 5 TX, BLE off, eight outgoing links, the existing message duplicate pool, and 32 KiB of additional internal pressure. The floors are 96 KiB free internal RAM and 40% free on 2 MiB PSRAM. All the queue slots are charged even when empty.

| HTV4 radio role | Dormant cap | Free internal | Margin above 96 KiB | Free PSRAM | Budget decision |
|---|---:|---:|---:|---:|---|
| Access | 2,048 | 97.5 KiB | 1,536 B | 914.1 KiB | Default |
| Access | 4,608 | 97.5 KiB | 1,536 B | 849.1 KiB | Retired stress case |
| Access with SD directory | 2,048 | 96.5 KiB | 512 B | 842.1 KiB | Separate controllers required |
| Access with SD directory | 4,608 | 96.5 KiB | 512 B | 777.1 KiB | Fails PSRAM floor by 43,093 B |

The budget includes 512 B of extra internal contingency for the calendar and another 1 KiB on a directory holder before SD driver costs. An additional 2 KiB of unplanned internal use puts the access radio at 95.5 KiB free. On a combined board just 1 KiB has that effect. A smaller external map cannot repair that shortfall.

Each board replaces the old 2,048 × 64 B home table once. Access radios reserve 128 cached 64 B handles. An SD directory holder uses the existing 80 KiB index, pages and handle cache. Two on-card banks with logs cost 5,259,264 B per copy at 20,000 IDs or 8,527,872 B at 32,767. The budget also reserves 2 KiB for the additional 32 bytes of up to eight priority copies per link on eight links. The host queue holds a token for the payload.

The ESP32-S3 link probe with ESP-IDF 5.5.5 and GCC 14.2.0 grew from 736,896 to 738,496 B. Static data remained 36,296 B and the IRAM span remained 98,304 B. The largest individual controller stack frame was 64 B. The probe links representative SDK functions and the controller. It does not initialize devices or measure total call depth, heap fragmentation, minimum free memory or DMA availability. The radio needs an on-device low-water measurement with Wi-Fi and the radio drivers running before qualification.

## The schedule and its limits

- Each 8-hour period has 160 three-minute rounds. The client gets up to four ordinary or six weak-link opportunities for one reading. Weak assignments use two adjacent positions at SF8 in SR or SF9 in MR where positions permit. Ordinary assignments use SF6 or SF7. The calendar can shorten retry lists when crowded. The network sends no individual reading receipts.
- The access radio inverts a fixed lane and phase to look up a single owner. Each owner costs 26 B in PSRAM, comprising a 2 B local ID, a 4 B last accepted cycle, a 4 B generation and a 16 B opaque handle allowance. The fixed calendar costs 816 B plus a 4,096 B scratch bitmap. At 2,048 owners the entire reservation is 58,160 B. The host's expanded event lists and RF histories belong to the simulator.
- Only an authenticated first decode for the current generation, owner and reporting cycle can enter forwarding. Repeats consume RF airtime but no extra queue entries. Duplicate state is volatile. A reset needs a fresh generation, a validated map and a safe start epoch. There is no claim of exactly-once delivery across resets, handoffs or a failed forward. Credentials and assignment distribution are assumed available in advance.
- Provision with the radio closed. Set the cap before loading owners. Reject excess assignments, overlapping positions and duplicate owners. The ESP allocator checks both byte-addressable pools, including outstanding commitments, before and after a PSRAM-only allocation. It releases the block on a failed post-check. Defer dormant admission on failure. Leave the existing message and alarm pools intact.

## Mixed service

The 192 four-hour replays comprise 24 scenarios with eight matched seeds each. Four dual-radio MR hubs and 20 single-radio SR sites carry the [paced regional service](loracell-booked/findings.md). The host compiles the [regional controller variant](../tools/loracell_r2/regional.c) against the original queue ABI. C checks slot ownership, first acceptance, duplicate rejection, packet packing, queue admission and tower Wi-Fi bookings. Python plans slots, generates RF outcomes and handles custody and routing. The Wi-Fi stress case holds a buffer for 500 ms after each exchange.

The busy 104-member group panel below has 8,443.5 planned DMs per hour, 8,320 regular readings per hour and 192 critical reports per hour. All populations include the original 416 residents. Each additional sensor generates one 16-byte reading per eight hours. Locations favor the SR sites at a 5 to 1 ratio per site relative to MR. The synchronized batch is planned in advance and leaves one available position for chat in each eligible SR row.

| Network IDs | Largest dormant roster | Steady district arrivals | DM proof, steady | Group within 60 s, steady | Batch at district by 3 h | DM proof, batch |
|---|---:|---:|---:|---:|---:|---:|
| 416 | 0 | — | 99.205% | 94.15% | — | — |
| 20,000 | 942 | 38,987 / 39,271 | 99.245% | 94.18% | 99.09% | 99.218% |
| 24,000 | 1,134 | 46,783 / 47,173 | 99.239% | 94.68% | 98.51% | 99.224% |
| 28,000 | 1,327 | 54,779 / 55,212 | 99.186% | 94.19% | 97.73% | 99.258% |
| 32,767 | 1,556 | 64,192 / 64,733 | 99.217% | 94.56% | 96.27% | 99.175% |

Each DM percentage uses 135,096 planned turns including blocked replies. A receipt must return to the sender before the conversation's one-hour deadline. Each case delivered 3,072 of 3,072 critical reports within 180 seconds. The same traffic appears in multiple cases. At 32,767 IDs only five of eight steady runs reached 99% DM proof, versus six of eight for residents alone. The smallest group also saw ten-second reach fall from 44.28% to 40.37% under steady load. Treat 99% as a pooled estimate.

Steady readings are scored for generation in the middle two hours with a final drain hour. A batch starts after warmup. At full population the reserved batch reached 249,160 of 258,808 at the district in three hours. Local decode over a full rotation reached 99.47%. The eight-hour figure excludes subsequent forwarding. The largest cluster trial put 4,257 sensors on one SR site using the larger pool. Queue occupancy reached 186/192 and three-hour arrival fell to 95.38% without the chat reserve. Split such a site before relying on more memory.

Across the 192 replays the controller checked 19,492,627 appointments and suppressed 10,685,276 repeated decodes. All owners had a position, though some received fewer retries. There were zero queue admission drops, zero Wi-Fi calendar overflows and three failed Wi-Fi transfers. These counts include repeated workloads. They do not measure field reliability.

## Reproduce

Use Python 3.11 with assertions enabled and a C11 compiler. The optional link probes use an activated ESP-IDF 5.5.5 environment. Skip both size commands for host-only replay. The memory table then uses the saved R2 budget with `link_checked=0`.

~~~sh
export PYTHONPATH=tools
out=$(mktemp -d)
python3.11 -B -m unittest loracell_dormant.test_calendar loracell_dormant.test_native
python3.11 -B -m loracell_dormant.run "$out/replay" --seeds 8 --jobs 4 --historical
python tools/loracell_r2/size.py --tx 5 > "$out/replay/control.json"
python tools/loracell_r2/size.py --tx 5 --dormant > "$out/replay/link.json"
python3.11 -B -m loracell_dormant.report "$out/replay"
cat "$out/replay/memory.csv"
~~~

Use `--seeds 1` for a short run or `--hold-ms 0` to remove the buffer hold. The matched report writes `summary.csv` from `runs.csv`. Seeds are 61305, 61319, 61330, 61342, 61343, 61353, 61356 and 61359. The lighter panel averages 2,770.5 DMs per hour. The 24-member and 104-member groups use separate controls.

The standalone lifetime test fills both maps for 1,095 consecutive periods. It expects one first acceptance per owner per period with perfect RF. This test exercises about one year of cycle arithmetic. It makes no assumptions about resets or hardware life.

~~~sh
cc -std=c11 -O2 -Wall -Wextra -Werror -I tools/loracell_r2 \
  tools/loracell_r2/dormant.c tools/loracell_dormant/soak.c -o "$out/soak"
"$out/soak"
~~~

© 2026 Jonathan Yantis. Text and code MIT. Original simulation tables CC BY 4.0.
