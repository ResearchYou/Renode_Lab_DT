#!/usr/bin/env bash
# Build tools/study/ud17/fw + hostfly_jump.c into a native flight program.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "$here/../../.." && pwd)"
out="$1"; shift
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
tree="$here/fw"
inc=(-I"$root/trusted/hostfly/shim" -I"$root/trusted/hostfly" -I"$tree/include" -I"$here")
common=(-std=gnu11 -O2 -ffp-contract=off -w)
for src in "$tree"/src/*.c; do
    gcc "${common[@]}" "${inc[@]}" "$@" -Dmain=fc_main -c "$src" -o "$tmp/$(basename "$src" .c).o"
done
gcc "${common[@]}" -Wall "${inc[@]}" "$@" "$here/hostfly_jump.c" "$tmp"/*.o -o "$out" -lm
