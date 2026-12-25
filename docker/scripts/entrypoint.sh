#!/usr/bin/env bash
# Run the VoltChain scenario against the participant firmware in /workspace/firmware.
#
#     exec /workspace/scripts/entrypoint.sh
#
# Writes labkit's results.json and report.html and the Renode logs to /workspace/output and
# exits 0 pass, 1 fail, 3 void (the trusted side did not build, did not run to its end or
# disagrees with itself: the run says nothing about the firmware). run_bms.sh draws the seed of the
# run, and with it the start phase, after the participant's build. BMS_SEED and BMS_PHASE_US repeat a run, and only
# with BMS_MATRIX=1, for mutant matrices and for looking at a run again: a graded run in which one of them is
# set is void, because firmware may know the answers of a stimulus it has seen.
# A red build or a changed trusted file ends the run before the emulation; the report then lists
# the checks as not run. The participant's code runs only inside labkit.sandbox (run_bms.sh).
set -uo pipefail
export PYTHONDONTWRITEBYTECODE=1

python3 -P -c 'import labkit; print("labkit", labkit.__version__)'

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
# A volume may come up writable for everyone; the sandbox refuses to start then.
chown root:root "$OUT" && chmod 0755 "$OUT"
rm -f "$OUT/results.json" "$OUT/report.html" "$OUT/bmu.build.log" "$OUT/renode.out" \
    "$OUT/renode.json" "$OUT/cmu.build.log" "$OUT/pdu.build.log"
rm -rf "$OUT/logs"
mkdir -p "$OUT/logs"

collect_logs() {
    if [ -d "$WORK/dump" ]; then
        cp -r "$WORK/dump/." "$OUT/logs/" 2>/dev/null || true
    fi
    for name in bmu.build.log cmu.build.log pdu.build.log renode.out renode.json; do
        if [ -f "$WORK/$name" ]; then
            cp "$WORK/$name" "$OUT/$name" 2>/dev/null || true
        fi
    done
}

if [ "${BMS_MATRIX:-}" != 1 ] && [ -n "${BMS_SEED:-}${BMS_PHASE_US:-}" ]; then
    echo "void: BMS_SEED or BMS_PHASE_US is set without BMS_MATRIX=1" >&2
    python3 -P "$HARNESS/tools/lab_results.py" --output "$OUT" \
        --refused "BMS_SEED or BMS_PHASE_US is set, and a graded run draws its own seed: unset them and run again"
    exit 3
fi

run_status=0
bash "$HARNESS/tools/run_bms.sh" "$FIRMWARE_DIR" "$WORK" "$RUN_SECONDS" || run_status=$?
collect_logs

matrix=()
if [ "${BMS_MATRIX:-}" = 1 ]; then
    matrix=(--matrix)
fi
args=("${matrix[@]}" --dump "$WORK/dump" --output "$OUT" --build-log "$WORK/bmu.build.log" --run-exit "$run_status")
if [ -f "$WORK/renode.json" ]; then
    args+=(--renode-run "$WORK/renode.json")
fi
if [ -f "$WORK/phase" ]; then
    args+=(--phase-us "$(cat "$WORK/phase")" --seed "$(cat "$WORK/seed")")
fi
if [ -f "$WORK/trusted.changed" ]; then
    args+=(--trusted-changed "$WORK/trusted.changed")
fi
if [ -f "$WORK/bmu.build.failed" ]; then
    reason="$(grep -m 1 -E "error:|undefined reference" "$WORK/bmu.build.log" 2>/dev/null || true)"
    if [ -z "$reason" ]; then
        reason="firmware build failed (see bmu.build.log)"
    fi
    echo "build failed: $reason" >&2
    args+=(--build-failed "$reason")
fi

python3 -P "$HARNESS/tools/lab_results.py" "${args[@]}"
status=$?
if [ "$run_status" -ne 0 ] && [ "$status" -eq 0 ]; then
    status=1
fi
exit "$status"
