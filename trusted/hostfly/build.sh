#!/usr/bin/env bash
# Build a firmware tree into a native flight program: build.sh FIRMWARE_DIR OUT_FILE [CFLAGS...]
# -D__arm__ builds the branches a tree keeps for the target.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tree="$1"; out="$2"; shift 2
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
inc=(-I"$here/shim" -I"$here" -I"$tree/include" -I"$tree/src")
common=(-std=gnu11 -O2 -ffp-contract=off -w)
for src in "$tree"/src/*.c; do
    gcc "${common[@]}" "${inc[@]}" "$@" -Dmain=fc_main -c "$src" -o "$tmp/$(basename "$src" .c).o"
done
gcc "${common[@]}" -Wall -I"$here" "$@" "$here/hostfly.c" "$tmp"/*.o -o "$out" -lm
