#!/usr/bin/env bash
# Quick check of the frame codec, no simulation: bash tests/run.sh
# TK_LEVEL=1 leaves out level 2's two functions; TK_FRAME names another tk_frame.c.
set -euo pipefail
app="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
out="$(mktemp -d "${TMPDIR:-/tmp}/tk-host.XXXXXX")"
trap 'rm -rf "$out"' EXIT
${CC:-cc} -std=gnu11 -Wall -Wextra -Wno-unused-parameter -O2 -DTK_LEVEL="${TK_LEVEL:-2}" \
	-I"$app/tests/host" -I"$app/include" \
	"$app/tests/test_frame.c" "${TK_FRAME:-$app/src/tk_frame.c}" -o "$out/test_frame"
"$out/test_frame"
