#!/usr/bin/env bash
# Run the QuakeNet core scenario against the participant firmware in /workspace/firmware.
#
#     exec /workspace/scripts/entrypoint.sh
#
# Runs harness/tools/run_station.sh (host suite, station build, one event, 45 virtual s of n7 and
# S1..S6, validator) and writes labkit's results.json and report.html to /workspace/output. The
# event is drawn from a fresh seed after the build; the report names it, and QN_SEED=<n> replays
# it. A build failure still gets a report with the compiler errors. Exit status: 0 pass, 1 fail,
# 3 void (the platform could not judge the run; it does not count).
set -uo pipefail

FIRMWARE_DIR=/workspace/firmware
SEED_DIR=/workspace/firmware_seed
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
QN_ROOT="$HARNESS" STATION_DIR="$FIRMWARE_DIR" QN_WORK="$WORK" QN_SUITE_DIR="$SEED_DIR/tests" \
    QN_N7_ELF="$HARNESS/n7.elf" QN_STATION_CACHE="$HARNESS/station-build" \
    bash "$HARNESS/tools/run_station.sh" "${QN_SEED:-}" >"$RUN_LOG" 2>&1
status=$?
stamp "== run_station done status=$status"
cat "$RUN_LOG"

# The full trusted log the checks read (n7's, not the stations'); the report embeds only a
# tail of it.
if [ -f "$WORK/run/n7.log" ]; then
    mkdir -p "$OUT/logs"
    cp "$WORK/run/n7.log" "$OUT/logs/n7.log" || true
fi
if [ -f "$WORK/station.build.log" ]; then
    cp "$WORK/station.build.log" "$OUT/build.log" || true
fi

args=(--output "$OUT" --run-log "$RUN_LOG" --build-log "$OUT/build.log"
    --native "$WORK/native.json" --truth "$WORK/run/truth.json")
case "$status" in
    0 | 1) args+=(--checks "$WORK/checks.json" --run-dir "$WORK/run") ;;
    4) args+=(--build-failed) ;;
    *)
        if [ -f "$WORK/checks.json" ]; then
            args+=(--checks "$WORK/checks.json")
        else
            text="run_station.sh stopped with exit status $status"
            [ ! -s "$WORK/void.txt" ] || text="$(head -c 400 "$WORK/void.txt")"
            args+=(--void "$text")
        fi
        args+=(--run-dir "$WORK/run")
        ;;
esac
stamp "== lab_results start"
python3 "$HARNESS/tools/lab_results.py" "${args[@]}"
result=$?
stamp "== lab_results done status=$result"
case "$result" in
    0 | 1 | 3) exit "$result" ;;
    *) echo "lab_results.py stopped with exit status $result: the run is void" >&2; exit 3 ;;
esac
