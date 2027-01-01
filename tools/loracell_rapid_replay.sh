#!/bin/sh
# MIT. Use from repository root with Python 3.11 and native dependencies.
set -eu
mkdir -p artifacts/local
base=$(mktemp -d artifacts/local/rapid.XXXXXXXX)
echo "$base"
sh tools/lc_tak/build.sh "$base/field8" field8
python3.11 -B tools/loracell_moving_city.py "$base/city"
python3.11 -B tools/loracell_rapid.py "$base" --workers "${WORKERS:-6}"
python3.11 -B tools/loracell_rapid_report.py "$base"
echo "$base/results"
