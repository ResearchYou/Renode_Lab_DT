#!/usr/bin/env bash
# Host suite of the TM24 pure functions, no simulation: bash tests/run.sh
set -euo pipefail
app="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
out="$(mktemp -d "${TMPDIR:-/tmp}/tm24-host.XXXXXX")"
trap 'rm -rf "$out"' EXIT
${CC:-cc} -std=c11 -Wall -Wextra -Werror -O2 -I"$app/include" \
	"$app/tests/test_tm24.c" "$app/tests/host_stubs.c" "$app/src/tm24.c" -o "$out/test_tm24"
"$out/test_tm24"
