#!/bin/sh
# Copyright (c) 2026 Jonathan Yantis. MIT. Run from the worktree root.
set -eu
mkdir -p artifacts/local
base=$(mktemp -d artifacts/local/service.XXXXXXXX)
echo "Fresh study under $base"
workers=${WORKERS:-6}
fixed="$base/fixed"
sh tools/lc_tak/build.sh "$fixed"
sh tools/loracell_beat_build.sh "$fixed"
loads="light event busy sensors municipal"
python3.11 -B tools/loracell_default5.py "$fixed/ten" --loads $loads --modes stock ten --workers "$workers"
python3.11 -B tools/loracell_default5.py "$fixed/five" --loads $loads --modes priority sparePlusAuto --workers "$workers"
python3.11 -B tools/loracell_beat_stress.py "$fixed" --workers "$workers"
more="$base/pressure"
mkdir -p "$more"
cp "$fixed/companion.so" "$more/"
for arm in quarter fast5 fast25
do
    mkdir "$more/$arm"
    cp "$fixed/$arm/companion.so" "$more/$arm/"
done
python3.11 -B tools/loracell_beat_pressure.py "$more" --workers "$workers"
for delay in 5 25
do
    mkdir "$more/guard$delay"
    cp "$fixed/fast$delay/companion.so" "$more/guard$delay/"
done
python3.11 -B tools/loracell_beat_guarded.py "$more" --workers "$workers"
python3.11 -B tools/loracell_beat_report.py "$base"
echo "$base/results"
queue="$base/balance"
sh tools/lc_tak/build.sh "$queue"
python3.11 -B tools/loracell_balanced.py "$queue" --workers "$workers"
python3.11 -B tools/loracell_balanced.py "$queue" --policies idle balanced --mode sparePlusAuto --workers "$workers"
python3.11 -B tools/loracell_balanced.py "$queue" --policies idle balanced --mode sparePlusAutoblind --workers 2
python3.11 -B tools/loracell_balance_report.py "$base"
echo "$queue/results"
