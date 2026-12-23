#!/bin/bash
# Run the YubiKey level 3 scenario against /workspace/firmware.
#
# The legacy [PASS]/[FAIL] lines and the >>> ... <<< summary stay on stdout for the
# persona harness; /workspace/harness/lab_results.py reads the same 31 lines and writes
# labkit's /workspace/output/results.json and report.html. A failed build still gets
# results.json (build.ok=false) and a report.html with the compiler error lines.
set -uo pipefail

OUT=/workspace/output
HARNESS=/workspace/harness
RUN_LOG=/tmp/yubikey-run.log

mkdir -p "$OUT"
rm -f "$OUT/results.json" "$OUT/report.html" "$OUT/build.log" "$RUN_LOG"

echo "============================================"
echo "  STM32F4 Mock HID Security Token Challenge"
echo "  Renode-based microcontroller emulation"
echo "============================================"
echo ""

if ! /workspace/scripts/build_firmware.sh; then
    echo ""
    python3 "$HARNESS/lab_results.py" --output "$OUT" \
        --build-log "$OUT/build.log" --build-failed
    exit $?
fi

echo ""

/workspace/scripts/run_test.sh 2>&1 | tee "$RUN_LOG"
run_status=${PIPESTATUS[0]}

echo ""
python3 "$HARNESS/lab_results.py" --output "$OUT" \
    --run-log "$RUN_LOG" --build-log "$OUT/build.log"
status=$?
if [ "$status" -ne 0 ]; then
    exit "$status"
fi
exit "$run_status"