#!/bin/sh
# Copyright (c) 2026 Jonathan Yantis. MIT. Offline only.
set -eu
mkdir -p artifacts/local
base=$(mktemp -d artifacts/local/gateway.XXXXXXXX)
echo "Fresh study under $base"
root="$base/overlap"
workers=${WORKERS:-6}
sh tools/lc_tak/build.sh "$root/field8" field8
python3.11 -B tools/loracell_overlap_inputs.py "$root"
python3.11 -B tools/loracell_atak_overlap.py "$root" --policies control both priority --workers "$workers"
python3.11 -B tools/loracell_atak_overlap.py "$root" --policies handover points --levels 0 30 --workers "$workers"
mkdir "$base/negative"
cp -R "$root/field8" "$root/city" "$base/negative/"
python3.11 -B tools/loracell_atak_overlap.py "$base/negative" --policies both priority --blind --seeds 61305 --levels 0 30 --workers "$workers"
python3.11 -B tools/loracell_overlap_report.py "$base"
echo "$root/results"
