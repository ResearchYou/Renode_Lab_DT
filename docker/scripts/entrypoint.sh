#!/usr/bin/env bash
# Run the AquaLine scenario against the participant firmware in /workspace/firmware.
#
#     exec /workspace/scripts/entrypoint.sh        # LAB_LEVEL=core|full, default full
#
# Writes labkit's results.json and report.html and the Renode logs to /workspace/output and
# exits 0 only when every check passed. A build failure or a failed host test still writes
# results.json and report.html. Participant code runs as uid 65534 in /tmp/plc-user; the
# harness, the scripts, /workspace/output and /tmp/plc are root-owned.
set -uo pipefail

FIRMWARE_DIR=/workspace/firmware
HARNESS=/workspace/harness
WORK=/tmp/plc
HOST_LOG="$WORK.host_tests.log"
OUT=/workspace/output
RUN_SECONDS=30
LEVEL="${LAB_LEVEL:-full}"

case "$LEVEL" in
    core) FAULTS=core ;;
    full) FAULTS=full ;;
    *)
        echo "LAB_LEVEL must be core or full: $LEVEL" >&2
        exit 2
        ;;
esac

mkdir -p "$OUT"
rm -f "$OUT/results.json" "$OUT/report.html" "$OUT/host_tests.log"
if [ ! -f "$FIRMWARE_DIR/tests/run.sh" ]; then
    echo "no participant firmware under $FIRMWARE_DIR; using $FIRMWARE_DIR" >&2
    FIRMWARE_DIR=/workspace/firmware_seed
fi

# 1. Host tests and the PLC build as uid 65534, then the trusted build, Renode and the node
#    logs in /tmp/plc (run_plc.sh kills every 65534 process before it copies anything out).
host_ok=yes
host_detail="trusted frame-layer test (native_test/test_modbus.c) passed"
if ! bash "$HARNESS/tools/run_plc.sh" "$FIRMWARE_DIR" "$FAULTS" "$RUN_SECONDS" "$WORK"; then
    reason="firmware build or Renode run failed (see the log above)"
    [ -f "$HOST_LOG" ] && cp "$HOST_LOG" "$OUT/host_tests.log"
    for log in plc.build.log field_node.build.log renode.err; do
        [ -f "$WORK/$log" ] && cp "$WORK/$log" "$OUT/$log"
    done
    if [ -f "$WORK.host_tests_failed" ]; then
        host_ok=no
        host_detail="trusted frame-layer test failed (see host_tests.log)"
        reason="native tests failed (see host_tests.log)"
    fi
    if [ -f "$OUT/plc.build.log" ]; then
        reason="$(grep -m 1 -E "error:|undefined reference" "$OUT/plc.build.log" || echo "$reason")"
    elif [ -f "$OUT/renode.err" ]; then
        reason="renode failed: $(tail -n 1 "$OUT/renode.err")"
    fi
    if [ -d "$WORK/dump" ]; then
        mkdir -p "$OUT/logs"
        cp -r "$WORK/dump/." "$OUT/logs/" 2>/dev/null || true
    else
        mkdir -p "$WORK/dump"
    fi
    python3 "$HARNESS/tools/lab_results.py" --plc-report "$HARNESS/tools/plc_report.py" \
        --dump "$WORK/dump" --output "$OUT" --level "$LEVEL" \
        --host-tests-ok "$host_ok" --host-tests-detail "$host_detail" \
        --build-log "$WORK/plc.build.log" --build-failed "$reason" 2>/dev/null
    exit 1
fi
[ -f "$HOST_LOG" ] && cp "$HOST_LOG" "$OUT/host_tests.log"
[ -f "$WORK/plc.build.log" ] && cp "$WORK/plc.build.log" "$OUT/plc.build.log"

# 2. Keep the Renode logs with the report.
mkdir -p "$OUT/logs"
cp -r "$WORK/dump/." "$OUT/logs/" 2>/dev/null || true
[ -f "$WORK/renode.out" ] && cp "$WORK/renode.out" "$OUT/renode.out"
[ -f "$WORK/renode.err" ] && cp "$WORK/renode.err" "$OUT/renode.err"

# 3. Validate the trusted logs, print every PASS/FAIL line, write results.json and report.html.
python3 "$HARNESS/tools/lab_results.py" --plc-report "$HARNESS/tools/plc_report.py" \
    --dump "$WORK/dump" --output "$OUT" --level "$LEVEL" \
    --build-log "$WORK/plc.build.log" --host-tests-ok yes 2>/dev/null
status=$?
exit "$status"