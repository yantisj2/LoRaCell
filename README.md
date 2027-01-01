# <img src="sites/loracell/public/icon-192.png" width="34" alt=""> LoRaCell 1G

LoRaCell is a proposed cellular network over LoRa for communities that
run their own repeaters. QK-TDMA schedules airtime for direct messages,
group chat and sensor reports. Operators can add a radio at a busy site
or link towns over LoRa without internet access.

[Results](https://loracell.net/#compare) · [Network designer](https://loracell.net/designer.html) · [Paper (PDF)](papers/loracell-1g-scaling-v2.pdf)

## Try the simulator

From the repository root, use Python 3.11 on macOS or Linux. Both commands
run offline with the standard library.

```sh
# Compare seven saved scenarios
python3.11 tools/simulate.py --saved

# Compare the previous and five-second calendars on the same 28 radios
python3.11 tools/simulate.py
```

With Make, the same commands are `make compare` and `make simulate`.
The [five-second pilot](docs/five-second/README.md) keeps the ten-second
authorization frame. ATAK is off by default. Use `python3.11 tools/simulate.py
pilot --help` for offline ATAK and field commissioning options. To repeat the
original 24 vs 28 radio experiment use `python3.11 tools/simulate.py --plans range range4`.

The [simulator guide](docs/simulator.md) covers traffic, topology, seeds,
CSV output and the compiled controller.

## Where would you add a radio?

At **8,439 planned DMs per hour** across 24 simulated sites, adding a
second radio at four hubs raised the share confirmed within a minute
from **71.78% to 77.62%**. Both layouts cleared 99% by the conversation
deadline in 9 of 12 runs. A 36-radio layout missed that target in every
run when demand shifted between towns.

The sender must receive a receipt from the recipient within one hour
of the first DM. Blocked replies count as misses.
[See what happened in the busiest town](docs/loracell-refresh/findings.md).

**Project status** · Simulator and C controller prototype. Radio testing
and gateway interoperability remain open.

## Explore the design

- [Operator guide](https://loracell.net/operators.html) · Plan access, backhaul and regional peering.
- [MeshCore and Meshtastic migration](https://loracell.net/compatibility.html) · Model a gateway on one busy link.
- [Research and documentation](docs/README.md) · Trace the protocol, simulations and known limitations.
- [Contributing](CONTRIBUTING.md) · Report a reproducible case or test a change.

Code and documentation are [MIT](LICENSE). Papers and original datasets
are [CC BY 4.0](PROVENANCE.md). © 2026 Jonathan Yantis.
