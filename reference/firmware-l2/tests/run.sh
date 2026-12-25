#!/usr/bin/env bash
# Sample tests of pin_check.c and policy.c on this computer, no simulation: tests/run.sh
set -euo pipefail
app="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
cc="$(command -v gcc || command -v clang)"
"$cc" -std=gnu11 -Wall -Wextra -g -I"$app/include" -I"$app/src" "$app/tests/test_samples.c" \
    "$app/src/pin_check.c" "$app/src/policy.c" -o "$out/samples"
"$out/samples"
"$cc" -std=gnu11 -Wall -Wextra -g -I"$app/include" -I"$app/src" "$app/tests/test_journal.c" "$app/src/journal.c" -o "$out/journal"
"$out/journal"
