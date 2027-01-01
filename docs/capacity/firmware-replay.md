# Five-second service with the compiled HTV4 controller

The municipal ring returned **16,633 of 16,848** planned DM receipts
(98.72%), below the 99% pilot target. A lighter star returned **1,229 of
1,230**. The compiled and Python runs agreed on all reported counters and
latency histograms for each workload. Traffic and topology both change
between rows, so these two examples cannot isolate a topology effect.

| Seed 61305 | Clients | Planned | Delivered | Receipt ≤60 s | Receipt by close | Missed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Municipal ring | 1,248 | 16,848 | 16,704 | 13,260 | 16,633 | 215 |
| Light star | 416 | 1,230 | 1,230 | 1,163 | 1,229 | 1 |

Both runs used 24 sites and 28 radios, with a second radio at each of
four hubs. Municipal traffic adds 832 sensors. Each run scored two hours
between warm-up and drain. All six planned DMs per conversation count,
including blocked replies. A receipt must return to the sender before the
conversation closes one hour after its opener. The 60 s clock starts when
each DM becomes ready. Both runs delivered 384 of 384 alarms within 180 s.

[Current controller results](firmware-replay-current.json) cover both trials.
The [first edition](firmware-replay.json) preserves the original hashes
cited in the paper. The GCC build uses the unsigned sensor record size
for the same 24-byte check. Fresh runs with GCC 16 and seed 61305
matched both sets of counters and latency histograms. Only the hash of
`regional.c` changed. Both datasets are CC BY 4.0, Jonathan Yantis.

The [datasheet verifier](../../tools/verify_datasheet.py) checks
these against the municipal profile, compiled sources and matching
five-second rows in the [service table](service.csv). A fresh replay
exits with an error if counters or latency histograms diverge.

## Reproduce offline

Use Python 3.11 with assertions enabled and a C11 compiler named `cc`.

```sh
python3.11 -B tools/loracell_firmware_replay.py --graph ring --load municipal --seed 61305
python3.11 -B tools/loracell_firmware_replay.py --graph star --load light --seed 61305
```

Each command saves both trials and a summary with C source hashes under a
fresh `artifacts/local/firmware-replay-*` directory. The [replay](../../tools/loracell_firmware_replay.py)
checks paired workload hashes, denominators and the actual appointment
times passed to the controller. Each outer site has an uplink and downlink
every 5 s in one 10 s authorization frame. The audit counted 23,040 turns
in each direction per run, including idle opportunities. The `full_run`
counters include warm-up and drain.

## What ran in C

The host compiles the [HTV4 regional controller](../../tools/loracell_r2/regional.c)
for queue admission, expedited alarm copies, parcel packing and local
Wi-Fi reservations. Each directed queue has 192 slots. Peak occupancy was
34 on the ring and 11 on the star. No compiled link insertions or local transfers
failed in either replay. The LAN model uses 3 ms transfers with no buffer
retention after completion.

The [access policy](qos.md) runs in Python. Its separate downlink
queue peaked at 185 in the ring. To admit first transmissions it shed
844 queued repeat attempts and refused 83 downlink insertions over the
two scored hours. These counts include repeats and cannot be subtracted
from the DM count. The earlier service sweep uses the same offered load
with different downlink admission. The verifier checks its demand against
this replay and checks the current outcomes separately.

Python schedules [radio appointments](../../tools/loracell_windows.py),
models losses, selects priority and idle retries, tracks custody and
scores end-to-end receipts. ATAK was off. These replays establish no
device timing or field capacity. The separate [two-board tests](../two-node-test.md)
exercise their own bench calendar. The [outage smoke test](../loracell-outage.md)
uses a different controller source and traffic population.

Simulation data © 2026 Jonathan Yantis, CC BY 4.0.
