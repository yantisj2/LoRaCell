# Sources and licensing

LoRaCell originated in the PToB working tree
on 2026-12-30. The working tree was based on
`1b5130efe60546a7ffb628448a0596172e2dc376`. LoRaCell has its own Git history.

The selection includes the QK and LoRaCell studies in `docs/`, their
simulation tools and tests in `tools/`, the C controller and ESP32-S3 link
probe in `tools/loracell_r2/`, and the static website and builder in
`sites/loracell/`. The frozen [v1 manifest](docs/qk-cell-v1.sha256)
identifies the original reference. The [QK design](docs/qk-cell.md)
records the input timing proposal's digest and the parameters used here.

Historical hardware citations now lead to [local reference notes](docs/ptob-sources.md)
or one of the three unmodified PToB configuration snapshots. The links
in the frozen study and the original result datasets retain their exact
bytes. No PToB repository history, laboratory workspace, credentials or
installed device images are part of this project.

## Terms

- Original code, documentation and configuration snapshots are copyright
  2026 Jonathan Yantis and distributed under the [MIT license](LICENSE).
- The [research papers](papers/CHANGELOG.md), their LaTeX sources and
  original figures are by Jonathan Yantis under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Original simulation tables, run data, link reports and chart datasets,
  including copies in the website, are by Jonathan Yantis under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- The bundled [Schibsted Grotesk](sites/loracell/public/assets/fonts/schibsted-grotesk-OFL.txt)
  and [Public Sans](sites/loracell/public/assets/fonts/OFL.txt) fonts retain
  their SIL Open Font License notices. See the [website credits](sites/loracell/PUBLISH.md)
  for the original sources. Third-party material retains its own terms.
