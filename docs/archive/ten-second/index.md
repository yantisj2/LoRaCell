# Ten-second service archive

Use the [current datasheet](../../../DATASHEET.md), [regional replay](../../simulator.md) and [mobile study](../../capacity/highway.md) for planning. The current 10 s authorization frame carries two 5 s service opportunities. A 10 s delivery deadline, ten-second public ID interval or 10 s active receiver check is a separate setting.

## Earlier controls

- [Mobile placement and capacity advertisements](highway.md) used the stock schedule, including its single feeder exchange per authorization. The archived CSVs retain 208 placement trials and 360 advertisement trials. [Earlier forced moves](ordinary-drive.md) and [GPS and admission bursts](roaming.md) used short mandatory cell crossings. Their speeds cannot be carried over to the current corridor.
- [Mixed-service comparison](service.csv) retains 64 previous, 64 five-second and 64 shared rows together for matching. The [active table](../../capacity/service.csv) contains only the latter two arms. The [original study](../../five-second/README.md) and [published service comparisons](../../loracell-refresh/findings.md) stay at their original paths for reproducibility. Historical model and paper manifests are unchanged.
- The old radio calendars remain available to historical drivers. The current pilot accepts only 5 s service. Add `--archive-control` to a fixed pilot run to include the older comparison explicitly.

## Recheck from the repository root

```sh
shasum -a 256 -c docs/archive/ten-second/SHA256SUMS
PYTHONPATH=tools python3.11 -B docs/archive/ten-second/loracell_mobile_sweep.py --root docs/archive/ten-second
python3.11 -B tools/simulate.py pilot run --load event --seed 61319 --archive-control
```

The three archived drivers preserve the original mobile schedule and scoring. They import shared modules from `tools/`. Their table checks are independent of the current mobile verifier. Code and documentation © Jonathan Yantis, MIT. Original simulation results CC BY 4.0.
