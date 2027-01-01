#!/bin/sh
# MIT. Separate, disposable native builds. Only the retransmission delay changes.
set -eu
base=$1
for profile in quarter fast5 fast25
do
    case "$profile" in
        quarter) delay=10000 ;;
        fast5) delay=5000 ;;
        fast25) delay=2500 ;;
    esac
    dir="$base/$profile"
    mkdir "$dir"
    cp tools/lc_tak/build.sh "$dir/"
    test "$(grep -c 'now+10000' tools/lc_tak/companion.cpp)" = 1
    sed "s/now+10000/now+$delay/" tools/lc_tak/companion.cpp > "$dir/companion.cpp"
    sh "$dir/build.sh" "$dir"
done
