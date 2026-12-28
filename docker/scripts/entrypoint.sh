#!/bin/bash
set -e

SCRIPTS=${SCRIPTS:-/workspace/scripts}
OUTPUT_DIR=${OUTPUT_DIR:-/workspace/output}

echo "============================================"
echo "  RP2040 Digital Twin POC"
echo "  Renode-based microcontroller emulation"
echo "============================================"
echo ""

# What an earlier run left must never be taken for the result of this one.
mkdir -p "$OUTPUT_DIR"
rm -f "${OUTPUT_DIR:?}"/{results.json,report.html,waveform.png,uart_output.txt,renode.log,build.log}

# Step 1: Build firmware. A build that fails gets a result and a report as well.
if ! { "$SCRIPTS/build_firmware.sh" 2>&1 | tee "$OUTPUT_DIR/build.log"; test "${PIPESTATUS[0]}" -eq 0; }; then
    echo ""
    echo "=== The build failed, nothing was simulated ==="
    python3 "$SCRIPTS/generate_report.py" "$OUTPUT_DIR" --build-failed "$OUTPUT_DIR/build.log"
    exit 1
fi

echo ""

# Step 2: Run in Renode and validate
"$SCRIPTS/run_test.sh"
