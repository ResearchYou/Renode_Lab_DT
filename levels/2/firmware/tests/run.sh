#!/usr/bin/env bash
# Quick check of the pure functions, no simulation: bash tests/run.sh [level], level 2 by default
# METER_SRC names another meter_pure.c.
set -euo pipefail
app="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
out="$(mktemp -d "${TMPDIR:-/tmp}/qt-host.XXXXXX")"
trap 'rm -rf "$out"' EXIT
${CC:-cc} -std=gnu11 -Wall -Wextra -Wno-unused-parameter -O2 -I"$app/include" \
	-DMETER_LEVEL="${1:-2}" "$app/tests/test_pure.c" "${METER_SRC:-$app/src/meter_pure.c}" \
	-o "$out/test_pure"
"$out/test_pure"
