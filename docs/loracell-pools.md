# HTV4 R2 memory and service limits

The field candidate keeps general Wi-Fi functions in IRAM and moves the optional RX optimization to flash. It keeps six RX and five TX buffers, 192 queue entries per configured outbound link and four or six scheduled sensor attempts. Limit dormant assignments to **2,048 per access radio**. Use two [separate Wi-Fi SD controllers](loracell-core/configuration.md) for a large directory. The [offline field app](htv4-diagnostic.md) uses this Wi-Fi configuration.

## Internal memory

The same ESP-IDF 5.5.5 and GCC 14.2.0 link roots ran four times with only the general and receive Wi-Fi IRAM options varied. All four include the pool manager. The original full pressure budget left 97.5 KiB. Reserve a further 512 B for the manager and transient stack. Credit only whole KiB of the smallest improvement in IRAM span, heap start and unoccupied shared data/instruction RAM, capped at 16 KiB. These measures overlap. The prior 32 KiB of driver pressure, static allowances and 96 KiB floor stay in force.

| Options retained in IRAM | Heap start moves earlier by | Conservative free internal | Gain vs previous |
|---|---:|---:|---:|
| Both | 0 B | 97 KiB | −0.5 KiB |
| RX only | 7,936 B | 104 KiB | 6.5 KiB |
| General only | 10,496 B | 107 KiB | 9.5 KiB |
| Neither | 18,432 B | 113 KiB | 15.5 KiB |

[Espressif documents the Wi-Fi performance tradeoff](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-reference/kconfig-reference.html#config-esp-wifi-rx-iram-opt) and [shared D/IRAM](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-reference/system/mem_alloc.html). Link differences are measured. Free internal heap under traffic is a forecast. The field app has a smaller feature set than the probe. Measure buffer service times, bursts, flash stalls and heap minima under live load before freezing a Wi-Fi placement.

## Feature pools

[The compiled controller](../tools/loracell_r2/pools.c) allocates PSRAM blocks at a configuration boundary. Access handles cost 32,768 B, the dormant map and scratch 58,160 B, visitor state 53,248 B, extra border policy 53,088 B, and each active neighbor 23,808 B. Message duplicate caches, common routes, custody and service budgets remain charged where applicable. The fixed PSRAM budget of 773,880 B includes 512 B for allocator overhead. Measured link changes receive no credit here.

| Role | Links | Free PSRAM | Released vs all roles |
|---|---:|---:|---:|
| Access with meters | 0 | 1,232,344 B | 296,800 B |
| Leaf with meters | 1 | 1,208,536 B | 272,992 B |
| Backhaul relay | 2 | 1,275,656 B | 340,112 B |
| District access with meters | 7 | 1,065,688 B | 130,144 B |
| Border only | 8 | 1,079,720 B | 144,176 B |
| All supported radio roles | 8 | 935,544 B | 0 B |

Pause the scheduler, account for pending allocations and enable only configured services. Give neighbors stable indices. Allocate additions first, check both heap floors and roll back on failure. Retiring an active block requires explicit confirmation that ownership, custody and borrowed pointers have drained. Nonempty link queues refuse retirement. A failed expansion cannot discard retained queues or duplicate history. Keep DMA, radio timing, the Wi-Fi calendar and task stacks internal. No changes run on a per-packet timer. An SD directory is outside this radio mask. Provisioning and the non-radio tables are still models.

## Latency sensitivity

Each of 48 matched workloads ran with the previous fixed controller and with five tower Wi-Fi exchange durations under role allocation. The 32 mixed runs span busy 24- and 104-member groups, a protected batch, and medium 104-member traffic at 32,767 IDs. The other 16 use the two [busy outage layouts](loracell-outage.md), separately from the dormant load. Eight seeds per case, 500 ms buffer retention, 288 runs in all. Local traffic and simulated deadlines use the C queues, map and booking code. The host retains application objects, RF, custody and routing.

| Exchange duration | Identical result counters vs 3 ms control | Missed Wi-Fi transfers | Weak outage DMs confirmed |
|---|---:|---:|---:|
| 3 ms | 48/48 | 0 | 16,273/16,410 |
| 3.5 ms | 48/48 | 0 | 16,273/16,410 |
| 4.5 ms | 48/48 | 0 | 16,273/16,410 |
| 6 ms | 33/48 | 6 | 16,281/16,410 |
| 10 ms | 4/48 | 1,829 | 16,261/16,410 |

The durations are sensitivity inputs independent of the four builds. The time at which a specific firmware profile diverges remains unknown. Matching counts exclude allocator metadata and the exchange duration itself. At 3–4.5 ms the busy 104-member steady case confirmed 134,038 of 135,096 DMs by one hour after the conversation opener. Just five of eight runs reached 99%. Critical sensors reached 3,072/3,072 by 180 seconds and group listeners reached 48,017/50,779 by 60 seconds. No increase in admitted traffic is assumed.

## Reproduce

~~~sh
out=$(mktemp -d)
export PYTHONPATH=tools
python3.11 -B -m unittest loracell_pools.test_pools
python3.11 -B -m loracell_pools.replay "$out/traffic" --seeds 8 --jobs 4
python3.11 -B -m loracell_pools.report "$out/traffic"
mkdir "$out/links"
for mode in both general rx flash
do
  python tools/loracell_r2/size.py --tx 5 --pools --wifi-code "$mode" > "$out/links/$mode.json"
done
python3.11 -B -m loracell_pools.memory "$out/costs" --links "$out/links"
~~~

Use the activated IDF environment for the four link probes. Omit the probes and the final `--links` argument to calculate PSRAM only. The default [dormant study](loracell-dormant.md) now excludes the retired 4,608-owner stress case, available as `--historical` for reproduction.

© 2026 Jonathan Yantis. MIT. Original simulation tables CC BY 4.0.
