#!/bin/sh
set -eu
root=$(dirname "$0")
out=${1:-artifacts/local/native}
mkdir -p "$out"
sdk=$(xcrun --show-sdk-path 2>/dev/null || echo '')
defs=""
case "${2:-}" in
  "") ;;
  packs) defs="-DLC_PACKS" ;;
  field8) defs="-DLC_WIDTH=8" ;;
  field16) defs="-DLC_WIDTH=16" ;;
  *) echo "Unknown companion variant" >&2; exit 2 ;;
esac
c++ $defs -std=c++17 -fPIC -O2 -Wall -Wextra -Werror -shared -I"$sdk/usr/include/libxml2" "$root/companion.cpp" $(pkg-config --cflags --libs libxml-2.0 openssl sqlite3) -o "$out/companion.so"
