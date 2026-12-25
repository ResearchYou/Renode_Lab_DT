#!/usr/bin/env bash
# PressGuard entrypoint. Three steps, in this order:
#
# 1. participant.py: build the channel firmware in /workspace/firmware and run the host suite as
#    another user, kill what they leave, compare the trusted files. Red: the run ends here with
#    results.json and report.html, the other checks "not run", exit code 1.
# 2. Draw the seed (PG_SEED when set), then run the Renode segments P, N and E one after another.
#    No participant process ran while the seed existed.
# 3. validate.py judges the trusted logs and writes results.json and report.html.
#
# Exit codes: 0 all 16 checks pass, 1 a check fails, 3 void (the platform failed), 2 bad PG_LEVEL.
set -uo pipefail
cd /

FIRMWARE_DIR=/workspace/firmware
SEED_DIR=/workspace/firmware_seed
TRUSTED=/workspace/trusted
OUT=/workspace/output
WORK=/tmp/pg
PART=/run/pg-participant
RUN_LOG=/tmp/pg-run.log
PG_LEVEL="${PG_LEVEL:-2}"
case "$PG_LEVEL" in 1|2|3|4) ;; *) echo "PG_LEVEL must be 1, 2, 3 or 4: $PG_LEVEL" >&2; exit 2 ;; esac
export PG_LEVEL
export PYTHONDONTWRITEBYTECODE=1

echo "PG_LEVEL=$PG_LEVEL"
echo "============================================"
echo "  PressGuard: two-channel safety controller"
echo "============================================"

mkdir -p "$OUT"
chmod go-w "$OUT"
rm -f "$OUT/results.json" "$OUT/report.html" "$OUT/build.log" "$RUN_LOG"
rm -rf "$OUT/logs" "$WORK"

if [ ! -f "$FIRMWARE_DIR/CMakeLists.txt" ]; then
    echo "no participant firmware under $FIRMWARE_DIR; using $SEED_DIR" >&2
    FIRMWARE_DIR="$SEED_DIR"
fi

python3 -P "$TRUSTED/tools/participant.py" "$FIRMWARE_DIR" "$OUT" "$PART"
rc=$?
[ "$rc" -eq 0 ] || exit "$rc"
chmod 0700 "$PART"

SEED="${PG_SEED:-}"
if [ -z "$SEED" ]; then
    SEED=$(( ( $(od -An -N4 -tu4 /dev/urandom) % 2147483647 ) + 1 ))
fi
export PG_SEED="$SEED"
echo "PG_SEED=$SEED"

# The trusted ELFs are prebuilt in the image, the channel's comes from participant.py.
WEST_BIN="$TRUSTED/tools/west_prebuilt.py"
[ "${PG_PREBUILT:-1}" != "0" ] || WEST_BIN=/opt/zephyr-venv/bin/west
PG_PARTICIPANT="$PART" PG_WORK="$WORK" WEST_PYTHON="$WEST_BIN" \
    bash "$TRUSTED/tools/run_segments.sh" "$SEED" --serial >"$RUN_LOG" 2>&1
seg_rc=$?
cat "$RUN_LOG"
if [ "$seg_rc" -ne 0 ]; then
    echo "run_segments exited $seg_rc; validate.py first judges how the segments ended (run-completes)" >&2
fi

python3 -P "$TRUSTED/tools/validate.py" "$WORK" -o "$OUT"
exit $?
