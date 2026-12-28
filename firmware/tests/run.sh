#!/usr/bin/env bash
# Quick check of the pure functions, no simulation: bash firmware/tests/run.sh
# SC_LEVEL=2 adds level 2's two functions; SC_PURE names another sc_pure.c.
set -euo pipefail
app="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
out="$(mktemp -d "${TMPDIR:-/tmp}/sc-host.XXXXXX")"
trap 'rm -rf "$out"' EXIT
${CC:-cc} -std=gnu11 -Wall -Wextra -Wno-unused-parameter -O2 -DSC_LEVEL="${SC_LEVEL:-1}" \
	-I"$app/include" "$app/tests/test_pure.c" "${SC_PURE:-$app/src/sc_pure.c}" -o "$out/test_pure"
"$out/test_pure"
