#!/usr/bin/env bash
# Run the QuakeNet core scenario against the participant firmware in /workspace/firmware.
#
#     exec /workspace/scripts/entrypoint.sh
#
# Builds /workspace/firmware as the station firmware, runs the trusted core network (seed 1,
# n7 + S1..S6 for 45 virtual s with F4 and F5) and writes labkit's results.json and
# report.html to /workspace/output. A build failure still gets results.json (build.ok=false)
# and a report.html showing the compiler error lines. Exits 0 only when all six checks pass.
set -uo pipefail

FIRMWARE_DIR=/workspace/firmware
SEED_DIR=/workspace/firmware_seed
SEED=1
HARNESS=/workspace/harness
WORK=/tmp/qn-harness
RUN_LOG=/tmp/qn-harness-run.log
OUT=/workspace/output

stamp() { printf '[%s] %s\n' "$(date +%H:%M:%S.%3N)" "$*"; }

stamp "== entrypoint start"
mkdir -p "$OUT"
rm -f "$OUT/results.json" "$OUT/report.html" "$OUT/build.log" "$RUN_LOG"
rm -rf "$OUT/logs"

if [ ! -f "$FIRMWARE_DIR/CMakeLists.txt" ]; then
    echo "no participant firmware under $FIRMWARE_DIR; using $SEED_DIR" >&2
    FIRMWARE_DIR="$SEED_DIR"
fi

echo "============================================"
echo "  QuakeNet: earthquake early warning"
echo "============================================"

# Redirect to a file rather than piping to tee: run_station can hold Renode's stdin open with
# a long `sleep` in a process substitution, and an inherited pipe fd would keep tee (and
# this script) waiting until that sleep exits.
QN_ROOT="$HARNESS" STATION_DIR="$FIRMWARE_DIR" QN_WORK="$WORK" \
    QN_N7_ELF="$HARNESS/n7.elf" QN_STATION_CACHE="$HARNESS/station-build" \
    bash "$HARNESS/tools/run_station.sh" "$SEED" >"$RUN_LOG" 2>&1
status=$?
stamp "== run_station done status=$status"
cat "$RUN_LOG"

# The full trusted log the checks read (n7's, not the stations'); the report embeds only a
# tail of it.
if [ -f "$WORK/run/n7.log" ]; then
    mkdir -p "$OUT/logs"
    cp -a "$WORK/run/n7.log" "$OUT/logs/n7.log" 2>/dev/null || true
fi
if [ -f "$WORK/station.build.log" ]; then
    cp "$WORK/station.build.log" "$OUT/build.log" 2>/dev/null || true
elif [ -f "$WORK/n7.build.log" ]; then
    cp "$WORK/n7.build.log" "$OUT/build.log" 2>/dev/null || true
fi

N7_ELF="$HARNESS/n7.elf"
[ -f "$N7_ELF" ] || N7_ELF="$WORK/apps/n7/build/zephyr/zephyr.elf"
if [ ! -f "$WORK/apps/station/build/zephyr/zephyr.elf" ] || [ ! -f "$N7_ELF" ]; then
    python3 "$HARNESS/tools/lab_results.py" --output "$OUT" \
        --build-failed --build-log "$OUT/build.log"
    exit $?
fi

stamp "== lab_results start"
python3 "$HARNESS/tools/lab_results.py" --output "$OUT" \
    --run-log "$RUN_LOG" --run-dir "$WORK/run" --build-log "$OUT/build.log"
result_status=$?
stamp "== lab_results done status=$result_status"
if [ "$result_status" -ne 0 ]; then
    exit "$result_status"
fi
exit "$status"
