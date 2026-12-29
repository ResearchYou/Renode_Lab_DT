#!/usr/bin/env bash
# Run the AquaLine scenario against the participant firmware in /workspace/firmware.
#
#     exec /workspace/scripts/entrypoint.sh        # LAB_LEVEL=core|full, default full
#
# Writes labkit's results.json and report.html and the Renode logs to /workspace/output.
# Exit 0: every check passed. 1: a check, the build or the frame-layer suite failed; after a red
# build or suite there is no run, and after a run the firmware cut short nothing is judged: the other
# checks are "not run". 3: the run is void, the
# platform failed and not the firmware. The order is that of labkit's SANDBOX.md: trusted build,
# participant build and suite as another user, comparison of the trusted files, and only then the
# draw, so nothing that ran for the participant can have seen it.
set -uo pipefail
cd /
umask 022

FIRMWARE_DIR=/workspace/firmware
HARNESS=/workspace/harness
WORK=/tmp/plc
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
if [ ! -f "$FIRMWARE_DIR/CMakeLists.txt" ]; then
    echo "no participant firmware under $FIRMWARE_DIR; using the starter" >&2
    FIRMWARE_DIR=/workspace/firmware_seed
fi

keep_logs() {
    local log
    for log in host_tests.log plc.build.log field_node.build.log renode.out renode.json; do
        [ -f "$WORK/$log" ] && cp "$WORK/$log" "$OUT/$log"
    done
    if [ -d "$WORK/dump" ]; then
        mkdir -p "$OUT/logs"
        cp -r "$WORK/dump/." "$OUT/logs/" 2>/dev/null || true
    fi
    return 0
}

void() {
    keep_logs
    python3 -P "$HARNESS/tools/lab_results.py" --output "$OUT" --work "$WORK" --level "$LEVEL" \
        --infrastructure-error "$(head -n 1 "$WORK.platform_error" 2>/dev/null || echo "the platform failed")" \
        2>"$OUT/validator.err"
    exit 3
}

# 1. The trusted build, then everything that runs participant code outside Renode.
bash "$HARNESS/tools/run_plc.sh" node "$WORK" || void
python3 -P "$HARNESS/tools/build_plc.py" --firmware "$FIRMWARE_DIR" --work "$WORK" --output "$OUT" --level "$LEVEL"
status=$?
case "$status" in
    0) ;;
    1)
        keep_logs
        [ -s "$OUT/results.json" ] && exit 1
        echo "build_plc.py wrote no results" >"$WORK.platform_error"
        void
        ;;
    *) void ;;
esac

# 2. The draw. No participant process is alive any more.
# AQL_PHASE_MS: delay the plant start relative to the PLC (trusted side, 0..1000 ms: the
# reference passes every check over that range on the host twin in steps of 25 ms and not at 1200 ms).
# When unset the phase is drawn per run from AQL_SEED (0..251 ms); AQL_PHASE_MS overrides,
# and AQL_SEED replays the draw. The seed also draws the tank's start level (AQL_LEVEL0_MM,
# 1440..1560) and the moment the storm passes 4.00 NTU (AQL_STORM_MS, 16900..18600) and
# the analyzer's first two readings after its second outage (AQL_BACK_X100, AQL_BACK2_X100, 10..496), so a run
# cannot be answered by the clock. With AQL_PHASE_MS set they keep 1500, 18100, 400 and 400 unless they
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
    BACK_X100="${AQL_BACK_X100:-400}"
    BACK2_X100="${AQL_BACK2_X100:-400}"
else
    PHASE_MS=$(( SEED % 252 ))
    PHASE_SOURCE="AQL_SEED"
    LEVEL0_MM="${AQL_LEVEL0_MM:-$(( 1440 + SEED / 252 % 121 ))}"
    STORM_MS="${AQL_STORM_MS:-$(( 16900 + SEED / 30492 % 1701 ))}"
    BACK_X100="${AQL_BACK_X100:-$(( 10 + SEED % 487 ))}"
    BACK2_X100="${AQL_BACK2_X100:-$(( 10 + SEED / 487 % 487 ))}"
fi
case "$PHASE_MS" in
    ''|*[!0-9]*)
        echo "AQL_PHASE_MS must be a non-negative integer: $PHASE_MS" >&2
        exit 2
        ;;
esac
if [ "$PHASE_MS" -gt 1000 ]; then
    echo "AQL_PHASE_MS must be at most 1000: $PHASE_MS" >&2
    exit 2
fi
for value in "$LEVEL0_MM" "$STORM_MS" "$BACK_X100" "$BACK2_X100"; do
    case "$value" in
        ''|*[!0-9]*) echo "AQL_LEVEL0_MM, AQL_STORM_MS, AQL_BACK_X100 and AQL_BACK2_X100 must be integers: $value" >&2; exit 2 ;;
    esac
done
export AQL_SEED="$SEED" AQL_PHASE_MS="$PHASE_MS" AQL_LEVEL0_MM="$LEVEL0_MM" AQL_STORM_MS="$STORM_MS" AQL_BACK_X100="$BACK_X100" AQL_BACK2_X100="$BACK2_X100"
echo "AQL_SEED=$SEED AQL_PHASE_MS=$PHASE_MS AQL_LEVEL0_MM=$LEVEL0_MM AQL_STORM_MS=$STORM_MS AQL_BACK_X100=$BACK_X100 AQL_BACK2_X100=$BACK2_X100 (from $PHASE_SOURCE; replay with these six)"


# 3. The run.
bash "$HARNESS/tools/run_plc.sh" run "$FAULTS" "$RUN_SECONDS" "$WORK" || void
keep_logs

# 4. Validate the trusted logs, print every PASS/FAIL line, write results.json and report.html.
python3 -P "$HARNESS/tools/lab_results.py" --plc-report "$HARNESS/tools/plc_report.py" \
    --stage "$WORK/stage.json" --output "$OUT" --work "$WORK" --level "$LEVEL" \
    --phase-ms "$PHASE_MS" --level0-mm "$LEVEL0_MM" --storm-ms "$STORM_MS" --back-x100 "$BACK_X100" --back2-x100 "$BACK2_X100" --seed "$SEED" 2>"$OUT/validator.err"
status=$?
if [ ! -s "$OUT/results.json" ]; then
    echo "VOID validator               no results.json was written (see validator.err)"
    status=3
fi
exit "$status"
