#!/usr/bin/env bash
# Run one measurement: run_bc.sh in its own WORK, then the end line and the log checksum.
set -uo pipefail
cd /work/trusted
start_s=$(date +%s)

WORK="$1"; shift
env WORK="$WORK" "$@" bash run_bc.sh
echo "rc=$? after_s=$(( $(date +%s) - start_s ))"

LOG="$WORK/out/bc-evidence.log"
echo "== end line"
grep -E ' end ' "$LOG" || echo "(no end line)"
echo "== tail"
tail -3 "$LOG"
echo "== checksum $(md5sum < "$LOG")"
echo "== renode log tail"
tail -4 "$WORK/renode.log"