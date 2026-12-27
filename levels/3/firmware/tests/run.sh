#!/usr/bin/env bash
# Quick check of the pure functions, no simulation: bash tests/run.sh
set -euo pipefail
app="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
out="$(mktemp -d "${TMPDIR:-/tmp}/tc-host.XXXXXX")"
trap 'rm -rf "$out"' EXIT
${CC:-cc} -std=gnu11 -Wall -Wextra -O2 -I"$app/include" \
	"$app/tests/test_pure.c" "$app/src/sched_pure.c" -o "$out/test_pure"
"$out/test_pure"
