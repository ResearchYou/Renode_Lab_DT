#!/usr/bin/env bash
# Sample tests of your functions on this computer, no simulation: bash tests/run.sh
set -euo pipefail
app="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
gcc -std=gnu11 -Wall -Wextra -g -I"$app/include" -I"$app/src" \
    "$app/tests/test_samples.c" "$app/src/mbap.c" "$app/src/rtu.c" -o "$out/samples"
"$out/samples"
