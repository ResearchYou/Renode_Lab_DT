#!/bin/bash
set -e

SCRIPTS=${SCRIPTS:-/workspace/scripts}
OUTPUT_DIR=${OUTPUT_DIR:-/workspace/output}
UART_FILE="${OUTPUT_DIR:?}/uart_output.txt"
RESC_FILE=/workspace/renode/run_test.resc

mkdir -p "$OUTPUT_DIR"
rm -f "$UART_FILE"

echo "=== Running RP2040 firmware in Renode ==="

renode --disable-xwt --console "$RESC_FILE" || true

echo ""
echo "=== UART Output ==="
cat "$UART_FILE" 2>/dev/null || echo "(none)"
echo ""

# The checks are in checks.py. They set the exit code: 0 passed, 1 failed, 3 does not count.
echo "=== Checks ==="
code=0
python3 "$SCRIPTS/generate_report.py" "$OUTPUT_DIR" || code=$?

echo ""
case $code in
    0) echo ">>> ALL REQUIRED CHECKS PASSED - Digital twin behaves as expected <<<" ;;
    3) echo ">>> THIS RUN DOES NOT COUNT - run it again <<<" ;;
    *) echo ">>> SOME CHECKS FAILED <<<" ;;
esac
exit $code
