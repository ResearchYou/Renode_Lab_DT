#!/usr/bin/env bash
# Sample tests of your functions on this computer, no simulation: tests/run.sh
set -euo pipefail
app="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
sources=()
for file in "$app"/src/*.c; do
    case "${file##*/}" in main.c | codec.c | engine.c) ;; *) sources+=("$file") ;; esac
done
gcc -std=gnu11 -Wall -Wextra -g -I"$app/include" -I"$app/src" "$app/tests/test_samples.c" "${sources[@]}" -lm -o "$out/samples"
"$out/samples"
