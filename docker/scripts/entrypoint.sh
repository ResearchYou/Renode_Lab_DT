#!/usr/bin/env bash
# Run the AquaLine scenario against the participant firmware in /workspace/firmware.
#
#     exec /workspace/scripts/entrypoint.sh        # LAB_LEVEL=core|full, default full
#
# Writes labkit's results.json and report.html and the Renode logs to /workspace/output and
# exits 0 only when every check passed. A build failure or a failed host test still writes
# results.json and report.html. Exit 3: the run is void, the platform failed and not the firmware. Participant code runs as uid 65534 in /tmp/plc-user; the
# harness, the scripts, /workspace/output and /tmp/plc are root-owned.
set -uo pipefail

FIRMWARE_DIR=/workspace/firmware
HARNESS=/workspace/harness
WORK=/tmp/plc
HOST_LOG="$WORK.host_tests.log"
OUT=/workspace/output
RUN_SECONDS=30
LEVEL="${LAB_LEVEL:-full}"

# AQL_PHASE_MS: delay the plant start relative to the PLC (trusted side, 0..60000 ms).
# When unset the phase is drawn per run from AQL_SEED (0..251 ms); AQL_PHASE_MS overrides,
# and AQL_SEED replays the draw. The seed also draws the tank's start level (AQL_LEVEL0_MM,
# 1440..1560) and the moment the storm passes 4.00 NTU (AQL_STORM_MS, 17100..18600), so a run
# cannot be answered by the clock. With AQL_PHASE_MS set the two keep 1500 and 18100 unless they
# are set as well. All are printed here, in the field-node BOOT lines and in the report.
SEED="${AQL_SEED:-}"
if [ -z "$SEED" ]; then
    SEED=$(( ( $(od -An -N4 -tu4 /dev/urandom) % 2147483647 ) + 1 ))
fi
case "$SEED" in
    ''|*[!0-9]*)
        echo "AQL_SEED must be a non-negative integer: $SEED" >&2
        exit 2
        ;;
esac
if [ -n "${AQL_PHASE_MS:-}" ]; then
    PHASE_MS="${AQL_PHASE_MS}"
    PHASE_SOURCE="AQL_PHASE_MS"
    LEVEL0_MM="${AQL_LEVEL0_MM:-1500}"
    STORM_MS="${AQL_STORM_MS:-18100}"
else
    PHASE_MS=$(( SEED % 252 ))
    PHASE_SOURCE="AQL_SEED"
    LEVEL0_MM="${AQL_LEVEL0_MM:-$(( 1440 + SEED / 252 % 121 ))}"
    STORM_MS="${AQL_STORM_MS:-$(( 17100 + SEED / 30492 % 1501 ))}"
fi
case "$PHASE_MS" in
    ''|*[!0-9]*)
        echo "AQL_PHASE_MS must be a non-negative integer: $PHASE_MS" >&2
        exit 2
        ;;
esac
if [ "$PHASE_MS" -gt 60000 ]; then
    echo "AQL_PHASE_MS must be at most 60000: $PHASE_MS" >&2
    exit 2
fi
for value in "$LEVEL0_MM" "$STORM_MS"; do
    case "$value" in
        ''|*[!0-9]*) echo "AQL_LEVEL0_MM and AQL_STORM_MS must be integers: $value" >&2; exit 2 ;;
    esac
done
export AQL_SEED="$SEED" AQL_PHASE_MS="$PHASE_MS" AQL_LEVEL0_MM="$LEVEL0_MM" AQL_STORM_MS="$STORM_MS"
echo "AQL_SEED=$SEED AQL_PHASE_MS=$PHASE_MS AQL_LEVEL0_MM=$LEVEL0_MM AQL_STORM_MS=$STORM_MS (from $PHASE_SOURCE; replay with these four)"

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
bash "$HARNESS/tools/run_plc.sh" "$FIRMWARE_DIR" "$FAULTS" "$RUN_SECONDS" "$WORK"
run_status=$?
if [ "$run_status" -ne 0 ]; then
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
    fi
    verdict=(--build-failed "$reason")
    if [ "$run_status" -eq 3 ]; then
        verdict=(--infrastructure-error "$(head -n 1 "$WORK.platform_error" 2>/dev/null || echo "the platform failed")")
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
        --build-log "$WORK/plc.build.log" "${verdict[@]}" \
        --phase-ms "$PHASE_MS" --level0-mm "$LEVEL0_MM" --storm-ms "$STORM_MS" --seed "$SEED" 2>"$OUT/validator.err"
    status=$?
    [ "$run_status" -eq 3 ] && status=3
    [ "$status" -eq 0 ] && status=1
    exit "$status"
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
    --build-log "$WORK/plc.build.log" --host-tests-ok yes \
    --phase-ms "$PHASE_MS" --level0-mm "$LEVEL0_MM" --storm-ms "$STORM_MS" --seed "$SEED" 2>"$OUT/validator.err"
status=$?
if [ ! -s "$OUT/results.json" ]; then
    echo "VOID validator               no results.json was written (see validator.err)"
    status=3
fi
exit "$status"
