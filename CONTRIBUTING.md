# Contributing to LoRaCell 2G (TDMA)

[Open an issue](https://github.com/yantisj2/LoRaCell/issues/new/choose) for
a reproducible bug or a specific change. Include the command, Python
version, seed, radio layout and expected and observed counts.

Use [Discussions](https://github.com/yantisj2/LoRaCell/discussions) for
questions and design ideas. In [operator reports](https://github.com/yantisj2/LoRaCell/discussions/categories/operator-reports),
share anonymized rates and time windows. Leave device IDs, messages,
locations and keys out of reports.

## Development setup

The [quick start](README.md#try-the-simulator) uses Python 3.11 alone.
For the full suite on Linux or macOS, install Make, a C11 compiler named
`cc`, Node.js 22 and `shasum`. The native TAK tests also use a C++17
compiler named `c++`, `pkg-config` and the development files for libxml2,
SQLite and OpenSSL. Run from the repository root.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
make check
```

`make test` runs the Python suites, including host-compiled controller
tests. `make check` adds site validation, the network designer, the
JavaScript envelope test and [evidence checks](papers/CHANGELOG.md).
Run `make smoke` for the four-row controller comparison.

## Where to work

| Area | Entry point |
| --- | --- |
| CLI and reproducible examples | [Simulator](tools/simulate.py) and [guide](docs/simulator.md) |
| Workload and scheduling | [Traffic](tools/loracell_dynamic.py) and [service policy](tools/loracell_service.py) |
| Delivery and independent checks | [Scoring](tools/loracell_delivery.py) and [endpoint tests](tools/test_loracell_e2e.py) |
| C queue controller | [C source](tools/loracell_r2/controller.c) and [Python adapter](tools/loracell_r2.py) |
| Website and designer | [Build guide](sites/loracell/PUBLISH.md) |
| Historical reference files | [Hardware assumptions](docs/ptob-sources.md) |

## Before opening a pull request

1. Add a small test that distinguishes the old and new behavior. Reuse
   the same traffic seeds when comparing policies. Include missed messages.
2. Keep exploratory runs and caches in `artifacts/local/`. Preserve
   published inputs and their manifests. Record the exact commands
   and [license](PROVENANCE.md) for new datasets.
3. Run `make check` and describe any remaining failures. Review
   [known simulator issues](docs/loracell-simulator-verification.md)
   separately from the regression suite.

For a local website, run `make serve` and open
[localhost](http://127.0.0.1:18964/). Use `make serve PORT=8080` if
needed. The build restores downloadable copies from the checked-in
studies and papers. Browser tests use [optional packages](requirements-site.txt).
