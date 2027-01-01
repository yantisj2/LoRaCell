# LoRaCell research papers

## 2027-01-01 · Planning a shared LoRa network · 2G first edition

[First edition PDF](loracell-2g-v1.pdf) · [LaTeX](loracell-2g-v1.tex) · [SHA-256 manifest](loracell-2g-v1.sha256)

This 17-page proposal follows an alarm through radio access, a tower LAN,
label switching, peering and receipt return. It distinguishes simulation
from [indoor radio observations](../docs/five-second/2027-01-01-radio.md).
Page 17 cites [PToB](https://ptob.dev/) timing research and describes the
checks readers can repeat. The manifest covers the manuscript, PDF,
radio summary and selected study inputs. Raw lab records remain private.

© 2027 Jonathan Yantis. Manuscript, original figures and observations
licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Build with Tectonic 0.17.0 from the repository root.

```sh
shasum -a 256 -c papers/loracell-2g-v1.sha256
out=$(mktemp -d)
SOURCE_DATE_EPOCH=1798804800 tectonic --outdir "$out" papers/loracell-2g-v1.tex
cmp papers/loracell-2g-v1.pdf "$out/loracell-2g-v1.pdf"
```

## 2026-12-30 · Scaling LoRa Networks with LoRaCell 1G · Second edition

[Public preview PDF](loracell-1g-scaling-v2.pdf) · [LaTeX](loracell-1g-scaling-v2.tex) · [SHA-256 manifest](loracell-1g-scaling-v2.sha256)

The second edition presents the approved 14-page study. The title block,
running headers and document metadata identify the edition. The text,
figures and results match the reviewed draft, including page 7's paired
retry-order comparison. Pages 10–11 study device admission and pending
messages after cold restarts. Pages 12–13 discuss mesh gateways and
traffic migration. These are simulations. The first edition remains
available at its original URL.

© 2026 Jonathan Yantis. Manuscript, original figures and data licensed
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Use Tectonic 0.17.0 from the repository root to check the edition and
rebuild into a temporary directory.

```sh
shasum -a 256 -c papers/loracell-1g-scaling-v2.sha256
out=$(mktemp -d)
SOURCE_DATE_EPOCH=1798632000 tectonic --outdir "$out" papers/loracell-1g-scaling-v2.tex
cmp papers/loracell-1g-scaling-v2.pdf "$out/loracell-1g-scaling-v2.pdf"
```

## 2026-12-30 · Scaling LoRa Networks with LoRaCell 1G · First edition

Draft 1 was approved for presentation. The first edition changes the review labels in the running header, title block and PDF metadata. All twelve pages retain the reviewed text, figures and data. The later shared gateway migration experiment appears separately on the website.

[First edition PDF](loracell-1g-scaling-v1.pdf) · [LaTeX](loracell-1g-scaling-v1.tex) · [SHA-256 manifest](loracell-1g-scaling-v1.sha256)

© 2026 Jonathan Yantis, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Verify and build from the project root using Tectonic 0.17.0.

```sh
shasum -a 256 -c papers/loracell-1g-scaling-v1.sha256
out=$(mktemp -d)
SOURCE_DATE_EPOCH=1798632000 tectonic --outdir "$out" papers/loracell-1g-scaling-v1.tex
```

## Archival reference

The [original manuscript](loracell-1g-scaling.pdf), [source](loracell-1g-scaling.tex)
and [manifest](loracell-1g-scaling.sha256) preserve the version cited in
the [migration study](../docs/loracell-migration.md). The second edition remains the final 1G public preview. The [paired trials](../docs/loracell-refresh/findings.md)
document sensitivity to the order of tied retries.
