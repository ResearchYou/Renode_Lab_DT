#!/usr/bin/env bash
set -euo pipefail

export SECTOR_INDEX="${SECTOR_INDEX:-${JOB_COMPLETION_INDEX:-0}}"
export OUTPUT_DIR="${OUTPUT_DIR:-/workspace/output}"

echo "======================================================"
echo "  GHOSTTAG APOCALYPSE // OFFLINE FIND-MESH HACKATHON"
echo "  nRF52840 + Zephyr + Renode + Kubernetes"
echo "======================================================"
echo "sector=$SECTOR_INDEX tags=${TAG_COUNT:-6} gateways=${GATEWAY_COUNT:-3}"
echo

mkdir -p "$OUTPUT_DIR"
rm -f "$OUTPUT_DIR"/gateway-*.log "$OUTPUT_DIR/tag-sample.log" \
    "$OUTPUT_DIR/renode.log" "$OUTPUT_DIR/renode-run.json" "$OUTPUT_DIR/validation.json" \
    "$OUTPUT_DIR/report.html" "$OUTPUT_DIR/report-legacy.html" \
    "$OUTPUT_DIR/results.json" "$OUTPUT_DIR/contract-gate.txt" \
    "$OUTPUT_DIR/firmware-built.txt" "$OUTPUT_DIR/protocol-build.status" \
    "$OUTPUT_DIR/protocol-build.log" "$OUTPUT_DIR/protocol-tests.log" \
    "$OUTPUT_DIR/protocol-refused.txt" "$OUTPUT_DIR/twin-skipped.txt" \
    "$OUTPUT_DIR/infrastructure-error.txt" "$OUTPUT_DIR/protocol-tests.status" \
    "$OUTPUT_DIR/trusted-inputs.txt" "$OUTPUT_DIR/tag-build.log"

set +e
/workspace/scripts/build_firmware.sh
BUILD_STATUS=$?
set -e

if [ "$BUILD_STATUS" -eq 4 ]; then
    # participant_build.py wrote the results: the validator may be one of the changed files.
    echo ">>> GHOSTTAG FLEET FAILED - trusted files changed during the build <<<"
    exit 1
fi
if [ "$BUILD_STATUS" -ne 0 ]; then
    echo
    echo "=== Writing failed validation report ==="
    python3 /workspace/scripts/validate_swarm.py || true
    if python3 /workspace/scripts/generate_report.py "$OUTPUT_DIR"; then
        mv -f "$OUTPUT_DIR/report.html" "$OUTPUT_DIR/report-legacy.html" || true
        echo "[PASS] report.html written to $OUTPUT_DIR"
    else
        echo "[FAIL] report generation failed"
    fi
    LAB_RESULTS_STATUS=0
    python3 /workspace/harness/lab_results.py --output "$OUTPUT_DIR" || LAB_RESULTS_STATUS=$?
    if [ "$LAB_RESULTS_STATUS" -eq 3 ]; then
        echo ">>> RUN VOID - the harness failed, this run does not count <<<"
        exit 3
    fi
    echo ">>> GHOSTTAG FLEET FAILED - complete the protocol TODOs <<<"
    exit 1
fi

echo
/workspace/scripts/run_test.sh
