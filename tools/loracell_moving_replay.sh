#!/bin/sh
# MIT. From repository root with Python 3.11 and the native build dependencies.
set -eu
mkdir -p artifacts/local
base=$(mktemp -d artifacts/local/mobile-replay.XXXXXXXX)
echo "$base"
sh tools/lc_tak/build.sh "$base/field8" field8
python3.11 -B tools/loracell_moving_city.py "$base/city"
mobile_study() {
    python3.11 -B tools/loracell_moving.py "$@" --workers "${WORKERS:-6}"
}
mobile_study "$base/runs"
mobile_study "$base/fallback" --modes leaders
mobile_study "$base/guarded" --modes guarded
mobile_study "$base/stable" --stable --seeds 61305 61319 61330 61342 --scenes stress --modes adaptive direct
mobile_study "$base/noack" --blind --seeds 61305 --modes adaptive direct --scenes route
python3.11 -B tools/loracell_moving_protection.py "$base" 2
python3.11 -B tools/loracell_moving_protection.py "$base" 3
python3.11 -B tools/loracell_moving_report.py "$base"
echo "$base/results"
