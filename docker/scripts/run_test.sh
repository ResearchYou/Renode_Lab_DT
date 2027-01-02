#!/usr/bin/env bash
set -uo pipefail

OUTPUT_DIR="${OUTPUT_DIR:-/workspace/output}"
RESC_FILE="${RESC_FILE:-/workspace/build/ghosttag.resc}"
MONO_GC_PARAMS="${MONO_GC_PARAMS:-soft-heap-limit=2g}"
export MONO_GC_PARAMS
export PYTHONPATH="${LABKIT_DIR:-/opt/labkit}"
# Processor seconds Renode may use: 120 for the graded 8 s and 6 tags, three times the dearest
# accepted run (docs/INSTRUCTOR.md).  Virtual time and the number of tags scale it.  The wall
# clock limit only stops a broken platform.
SECONDS_RUN="${SIMULATION_SECONDS:-8}"
TAGS_RUN="${TAG_COUNT:-6}"
CPU_BUDGET=$((120 * SECONDS_RUN * (TAGS_RUN > 6 ? TAGS_RUN : 6) / 48))
WALL_LIMIT=$((CPU_BUDGET + 600))
mkdir -p "$OUTPUT_DIR"
rm -f "$OUTPUT_DIR"/gateway-*.log "$OUTPUT_DIR/tag-sample.log" \
      "$OUTPUT_DIR/renode.log" "$OUTPUT_DIR/renode-run.json" "$OUTPUT_DIR/journal-writes.txt" "$OUTPUT_DIR/validation.json" \
      "$OUTPUT_DIR/report.html" "$OUTPUT_DIR/report-legacy.html" \
      "$OUTPUT_DIR/results.json" "$OUTPUT_DIR/result.log"

echo "=== Generating deterministic BLE city sector ==="
RESC_OUTPUT="$RESC_FILE" python3 /workspace/scripts/generate_swarm_resc.py

echo "=== Running position-aware BLE fleet in Renode ==="
echo "[INFO] Renode Mono GC parameters: $MONO_GC_PARAMS"
set +e
(
    # Renode logs every access to an address without a peripheral: 1 GiB per log at most, or
    # one row could fill the node's disk. Past it Renode stops, and the run is void.
    ulimit -f $((1024 * 1024))
    # --plain: with --console and stdin at its end, Renode's monitor loop burns a processor.
    exec python3 -P -m labkit.resc run "$RESC_FILE" "$OUTPUT_DIR/renode.log" \
        --plain --timeout "$WALL_LIMIT" --cpu-budget "$CPU_BUDGET" --busy-limit 0.6 \
        --out "$OUTPUT_DIR/renode-run.json"
)
RENODE_STATUS=$?
set -e
echo "Renode exit status: $RENODE_STATUS"
echo "[INFO] Renode run: $(tr -d '\n' <"$OUTPUT_DIR/renode-run.json" || true)"

# The result is printed first and the gateways' lines after it.  Its first line names the failed
# checks, so the validator and the report run into a file before anything of them is shown.
RESULT_LOG="$OUTPUT_DIR/result.log"
{
    echo "=== Validating fleet behavior ==="
    set +e
    python3 /workspace/scripts/validate_swarm.py
    VALIDATION_STATUS=$?
    python3 /workspace/scripts/generate_report.py "$OUTPUT_DIR"
    REPORT_STATUS=$?
    set -e

    if [ "$RENODE_STATUS" -ne 0 ]; then
        echo "[FAIL] Renode did not exit cleanly; inspect $OUTPUT_DIR/renode.log"
    fi
    if [ "$REPORT_STATUS" -eq 0 ]; then
        mv -f "$OUTPUT_DIR/report.html" "$OUTPUT_DIR/report-legacy.html" || true
        echo "[PASS] report.html written to $OUTPUT_DIR"
    else
        echo "[FAIL] report generation failed"
    fi
    LAB_RESULTS_STATUS=0
    python3 /workspace/harness/lab_results.py --output "$OUTPUT_DIR" || LAB_RESULTS_STATUS=$?
} >"$RESULT_LOG" 2>&1
python3 -I - "$OUTPUT_DIR/results.json" <<'PY' || true
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as handle:
        results = json.load(handle)
except (OSError, ValueError):
    print("Result: no results.json was written")
    raise SystemExit
if results.get("verdict") == "void":
    print("Result: the run could not be judged (the grader failed, not your code)")
    raise SystemExit
failed = [check["title"] for check in results["checks"] if check["passed"] is False]
total = len(results["checks"])
print(f"Result: {len(failed)} of {total} checks failed: " + "; ".join(failed) if failed
      else f"Result: all {total} checks passed")
PY
cat "$RESULT_LOG"

if ls "$OUTPUT_DIR"/gateway-*.log >/dev/null 2>&1; then
    echo "=== Gateway evidence ==="
    grep -hE 'GHOST_(GATEWAY_READY|SIGHT|ROGUE|REPLAY|SUMMARY)|FATAL' \
        "$OUTPUT_DIR"/gateway-*.log | tail -120 || true
else
    echo "[ERROR] no gateway UART evidence was produced"
fi

if [ -f "$OUTPUT_DIR/journal-writes.txt" ]; then
    sed 's/^/[INFO] journal writes: /' "$OUTPUT_DIR/journal-writes.txt"
fi

if [ "$LAB_RESULTS_STATUS" -eq 3 ]; then
    echo ">>> RUN VOID - the harness failed, this run does not count <<<"
    exit 3
fi
if [ "$RENODE_STATUS" -eq 0 ] && [ "$VALIDATION_STATUS" -eq 0 ] && [ "$LAB_RESULTS_STATUS" -eq 0 ]; then
    echo ">>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<"
    exit 0
fi

echo ">>> GHOSTTAG FLEET FAILED - complete the protocol TODOs <<<"
exit 1
