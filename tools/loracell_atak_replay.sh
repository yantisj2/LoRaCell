#!/bin/sh
# MIT. Run offline at repository root. Writes a new local experiment each time.
set -eu
mkdir -p artifacts/local
base=$(mktemp -d artifacts/local/handover.XXXXXXXX)
echo "$base"
workers=${WORKERS:-6}
runs="$base/recovery"
mkdir -p "$base/negative" "$base/holdout"
sh tools/lc_tak/build.sh "$runs/field8" field8
python3.11 -B tools/loracell_moving_city.py "$runs/city"
python3.11 -B tools/loracell_rapid.py "$runs" --variants B C --workers "$workers"
python3.11 -B tools/loracell_atak_recovery.py "$runs" --workers "$workers"
python3.11 -B tools/loracell_atak_burst.py "$runs" --modes fallback burst edge-gap edge --workers "$workers"
cp -R "$runs/field8" "$base/holdout/"
python3.11 -B tools/loracell_atak_holdout.py "$base/holdout"
python3.11 -B tools/loracell_atak_refresh.py "$base" --workers "$workers"
python3.11 -B tools/loracell_atak_refresh.py "$base" --gap --workers "$workers"
python3.11 -B tools/loracell_atak_report.py "$runs"
python3.11 -B tools/loracell_atak_report.py "$base/holdout" --holdout
python3.11 -B tools/loracell_atak_report.py "$base" --combined
cp -R "$runs/field8" "$runs/city" "$base/negative/"
python3.11 -B tools/loracell_atak_burst.py "$base/negative" --modes edge --seeds 61305 --blind --workers 4
python3.11 -B tools/loracell_atak_refresh.py "$base" --blind --workers 4
python3.11 -B tools/loracell_atak_report.py "$base/negative" --negative
echo "$base/recovery/results and $base/holdout/results"
