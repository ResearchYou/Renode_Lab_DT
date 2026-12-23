#!/usr/bin/env bash
# Copy a passing dump into trusted/tools/tests/plant_ref (run inside the lab image).
set -euo pipefail
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="${PG_WORK:-/tmp/pg}"
OUT="$TOOLS/plant_ref"
mkdir -p "$OUT"
cp "$WORK/dump/n2.log" "$OUT/"
cp "$WORK/dump/n3.log" "$OUT/"
cp "$WORK/renode.err" "$OUT/"
exit 0