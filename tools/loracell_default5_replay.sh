#!/bin/sh
# MIT. Copyright (c) 2026 Jonathan Yantis. Run from the LoRaCell root.
set -eu
mkdir -p artifacts/local
base=$(mktemp -d artifacts/local/five-replay.XXXXXXXX)
echo "Writing a new trial set under $base"
sh tools/lc_tak/build.sh "$base"
run_study() {
    python3.11 -B tools/loracell_default5.py "$@" --workers "${WORKERS:-8}"
}
loads="light event busy sensors municipal"
run_study "$base/control" --loads $loads --modes stock ten five
run_study "$base/civic" --loads $loads --modes priority admitted
run_study "$base/residual" --loads $loads --modes spare
run_study "$base/qualified" --loads $loads --modes sparePlus
run_study "$base/reduced" --loads municipal sensors --modes sparePlusLeads
run_study "$base/auto" --loads $loads --modes sparePlusAuto
run_study "$base/force" --loads municipal sensors --modes sparePlusAutoAll
run_study "$base/extra" --loads $loads --modes priority sparePlusAuto --seeds 61343 61353 61356 61359 --graphs ring
run_study "$base/verification" --loads busy --modes sparePlusAutoblind --seeds 61305 --graphs ring
python3.11 -B tools/loracell_default5_report.py "$base"
echo "Results under $base/results"
