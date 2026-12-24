#!/bin/bash
# Run the token in Renode and leave the evidence for harness/lab_results.py.
#
#   run_test.sh SEED
#
# This script prints no verdict. The evidence is in /workspace/output/renode.log (the mock
# host) and in /tmp/yk-run, which is made here, after the participant's build has ended.
#
# YK_POWER_ON=00:00:00.100000 shortens each of the three power-ups from 1 s. It measures how
# much of the second a firmware uses (docs/INSTRUCTOR.md, "Limits and margins").
set -uo pipefail

SEED="$1"
OUTPUT_DIR=/workspace/output
RUN_DIR=/tmp/yk-run
UART_FILE="$OUTPUT_DIR/token_uart.txt"
# A run takes about 40 s; the limit only ends a simulator that hangs.
RENODE_TIMEOUT=240

rm -rf "$RUN_DIR"
mkdir -m 0700 "$RUN_DIR" || exit 3
rm -f "$UART_FILE" "$OUTPUT_DIR/renode.log"
: > "$RUN_DIR/flash_cr.log"
sed "s/RunFor \"00:00:01\"/RunFor \"${YK_POWER_ON:-00:00:01}\"/" \
    /workspace/renode/run_test.resc >"$RUN_DIR/run.resc" || exit 3
python3 /workspace/harness/token_script.py --seed "$SEED" --out "$RUN_DIR" || exit 3

echo "=== Running STM32F4 mock HID token scenario in Renode (seed $SEED) ==="
timeout -k 10 "$RENODE_TIMEOUT" renode --disable-xwt --console \
    "$RUN_DIR/run.resc" >"$RUN_DIR/console.log" 2>&1
echo "renode exit code $?"

echo ""
echo "=== Token UART output (what your firmware printed; not graded) ==="
# The prefix keeps a printed line from looking like a line of the grader.
[ -f "$UART_FILE" ] && sed 's/^/uart| /' "$UART_FILE"
cp "$RUN_DIR/console.log" "$OUTPUT_DIR/renode-console.txt"
cp "$RUN_DIR/flash_cr.log" "$OUTPUT_DIR/flash_cr.log"
exit 0
