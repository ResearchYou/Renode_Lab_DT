#!/usr/bin/env bash
# Run the VoltChain scenario against the participant firmware in /workspace/firmware.
#
#     exec /workspace/scripts/entrypoint.sh
#
# Writes labkit's results.json and report.html and the Renode logs to /workspace/output and
# exits 0 pass, 1 fail, 3 void (the trusted side did not build, did not run to its end or
# disagrees with itself: the run says nothing about the firmware). BMS_PHASE_US (microseconds the participant node n0 starts after the trusted
# nodes' tick grid, 0..99999) is the trusted phase knob; when unset the entrypoint draws one
# per run and prints it first, so the run can be replayed with BMS_PHASE_US=<n>. A build
# failure still writes results.json (build not ok) and report.html with the compiler errors.
# Participant code is built as uid 65534 in /tmp/vc-user; the harness, the scripts,
# /workspace/output and /tmp/vc are root-owned.
set -uo pipefail

# The phase knob is the first line of the run log. An explicit BMS_PHASE_US overrides the
# draw (0 is the unchanged timeline); the draw is one of 1000 values in steps of the 100 us
# Renode quantum.
if [ -n "${BMS_PHASE_US:-}" ]; then
    PHASE_US="$BMS_PHASE_US"
    PHASE_SOURCE="BMS_PHASE_US"
else
    PHASE_US=$(( ($(od -An -N4 -tu4 /dev/urandom) % 1000) * 100 ))
    PHASE_SOURCE="drawn"
fi
case "$PHASE_US" in
    ''|*[!0-9]*) echo "BMS_PHASE_US must be 0..99999: $PHASE_US" >&2; exit 2 ;;
esac
if [ "$PHASE_US" -gt 99999 ]; then
    echo "BMS_PHASE_US must be 0..99999: $PHASE_US" >&2
    exit 2
fi
export BMS_PHASE_US="$PHASE_US"
echo "BMS_PHASE_US=$PHASE_US (phase from $PHASE_SOURCE; replay with BMS_PHASE_US=$PHASE_US)"
python3 -c 'import labkit; print("labkit", labkit.__version__)'

FIRMWARE_DIR=/workspace/firmware
if [ ! -f "$FIRMWARE_DIR/CMakeLists.txt" ]; then
    echo "no participant firmware under $FIRMWARE_DIR; using /workspace/firmware_seed" >&2
    FIRMWARE_DIR=/workspace/firmware_seed
fi
HARNESS=/workspace/harness
WORK=/tmp/vc
OUT=/workspace/output
RUN_SECONDS=41

mkdir -p "$OUT"
rm -f "$OUT/results.json" "$OUT/report.html" "$OUT/bmu.build.log" "$OUT/renode.out" \
    "$OUT/renode.err" "$OUT/cmu.build.log" "$OUT/pdu.build.log"
rm -rf "$OUT/logs"
mkdir -p "$OUT/logs"

collect_logs() {
    if [ -d "$WORK/dump" ]; then
        cp -r "$WORK/dump/." "$OUT/logs/" 2>/dev/null || true
    fi
    for name in bmu.build.log cmu.build.log pdu.build.log renode.out renode.err; do
        if [ -f "$WORK/$name" ]; then
            cp "$WORK/$name" "$OUT/$name" 2>/dev/null || true
        fi
    done
}

run_status=0
bash "$HARNESS/tools/run_bms.sh" "$FIRMWARE_DIR" "$WORK" "$RUN_SECONDS" || run_status=$?
collect_logs

renode_exit=0
if [ -f "$WORK/renode.exit" ]; then
    renode_exit="$(cat "$WORK/renode.exit")"
fi

if [ -f "$WORK/bmu.build.failed" ]; then
    reason="$(grep -m 1 -E "error:|undefined reference" "$WORK/bmu.build.log" 2>/dev/null || true)"
    if [ -z "$reason" ]; then
        reason="firmware build failed (see bmu.build.log)"
    fi
    echo "build failed: $reason" >&2
    python3 "$HARNESS/tools/lab_results.py" --dump "$WORK/dump" --output "$OUT" \
        --build-log "$WORK/bmu.build.log" --build-failed "$reason" \
        --renode-exit "$renode_exit" --phase-us "$PHASE_US"
    exit 1
fi

python3 "$HARNESS/tools/lab_results.py" --dump "$WORK/dump" --output "$OUT" \
    --build-log "$WORK/bmu.build.log" --renode-exit "$renode_exit" --run-exit "$run_status" \
    --phase-us "$PHASE_US"
status=$?
if [ "$run_status" -ne 0 ] && [ "$status" -eq 0 ]; then
    status=1
fi
exit "$status"
