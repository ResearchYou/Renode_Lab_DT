#!/usr/bin/env bash
# Sample tests of your functions on this computer, no simulation: tests/run.sh
set -euo pipefail
app="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
sources=()
for file in "$app"/src/*.c; do
    case "${file##*/}" in main.c | pmu.c) ;; *) sources+=("$file") ;; esac
done
gcc -std=gnu11 -Wall -Wextra -Wno-int-to-pointer-cast -g -I"$app/include" -I"$app/src" "$app/tests/test_samples.c" "${sources[@]}" -o "$out/samples"
"$out/samples"
