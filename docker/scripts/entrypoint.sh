#!/bin/bash
# Build /workspace/firmware, run the YubiKey level 3 session, judge it.
#
# Writes labkit's /workspace/output/results.json and report.html, also when the build fails.
# Exit code: 0 pass, 1 fail, 3 void (the platform could not judge the run).
#
# The requests are drawn from a seed that this script draws after the build. YK_SEED=<number>
# repeats a run; results.json and the console show the seed of every run.
set -uo pipefail

OUT=/workspace/output
HARNESS=/workspace/harness

mkdir -p "$OUT"
rm -f "$OUT/results.json" "$OUT/report.html" "$OUT/build.log"

echo "============================================"
echo "  STM32F4 Mock HID Security Token Challenge"
echo "  Renode-based microcontroller emulation"
echo "============================================"
echo ""

if ! /workspace/scripts/build_firmware.sh; then
    echo ""
    exec python3 "$HARNESS/lab_results.py" --output "$OUT" \
        --build-log "$OUT/build.log" --build-failed
fi

SEED="${YK_SEED:-$(od -An -N4 -tu4 /dev/urandom | tr -d ' ')}"
echo ""
/workspace/scripts/run_test.sh "$SEED"

echo ""
exec python3 "$HARNESS/lab_results.py" --output "$OUT" --seed "$SEED" \
    --build-log "$OUT/build.log"
