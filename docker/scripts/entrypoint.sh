#!/usr/bin/env bash
# PressGuard entrypoint: build the participant channel firmware in /workspace/firmware, run
# the three Renode segments P, N and E serially with seed PG_SEED (drawn from /dev/urandom
# when unset and printed in the first run-log line and report header), validate the trusted
# logs, and write /workspace/output/results.json and report.html.
#
# Exits 0 only when all 15 checks pass. A firmware that does not compile writes results.json
# with build.ok=false and report.html with the compiler errors, and fails without Renode.
set -uo pipefail

FIRMWARE_DIR=/workspace/firmware
SEED_DIR=/workspace/firmware_seed
TRUSTED=/workspace/trusted
PG_LEVEL="${PG_LEVEL:-2}"
case "$PG_LEVEL" in 1|2|3|4) ;; *) echo "PG_LEVEL must be 1, 2, 3 or 4: $PG_LEVEL" >&2; exit 2 ;; esac
export PG_LEVEL
OUT=/workspace/output
WORK=/tmp/pg
SEED="${PG_SEED:-}"
if [ -z "$SEED" ]; then
    SEED=$(( ( $(od -An -N4 -tu4 /dev/urandom) % 2147483647 ) + 1 ))
fi
export PG_SEED="$SEED"
STAGE_ROOT=/tmp/pg-stage
RUN_LOG=/tmp/pg-run.log

echo "PG_SEED=$SEED"
echo "PG_LEVEL=$PG_LEVEL"

mkdir -p "$OUT"
rm -f "$OUT/results.json" "$OUT/report.html" "$OUT/build.log" "$RUN_LOG"
rm -rf "$OUT/logs" "$WORK" "$STAGE_ROOT"

if [ ! -f "$FIRMWARE_DIR/CMakeLists.txt" ]; then
    echo "no participant firmware under $FIRMWARE_DIR; using $SEED_DIR" >&2
    FIRMWARE_DIR="$SEED_DIR"
fi

echo "============================================"
echo "  PressGuard: two-channel safety controller"
echo "============================================"

# Stage the firmware under /tmp because the participant tree may be read-only. The same
# interface as the graded native suite: overwrite the nine interface headers in the staged
# copy with the trusted ones before the west build.
if [ -f "$FIRMWARE_DIR/tests/Makefile" ]; then
    STAGE="$STAGE_ROOT/fw"
    FAULTS_MODE="${CH_FAKE_OUTPUT_FAULTS:-off}"
else
    STAGE="$STAGE_ROOT/fake_ch"
    FAULTS_MODE="${CH_FAKE_OUTPUT_FAULTS:-on}"
fi
mkdir -p "$STAGE_ROOT"
cp -r "$FIRMWARE_DIR" "$STAGE"
mkdir -p "$STAGE/include" "$STAGE/src"
cp "$TRUSTED/native/include/pressguard.h" "$STAGE/include/pressguard.h"
for h in pg_codec supervision inputs twohand stroke valvemon crossmon scan; do
    cp "$TRUSTED/native/include/$h.h" "$STAGE/src/$h.h"
done

# Trusted ELFs are prebuilt in the image; only the participant channel app is built.
if [ "${PG_PREBUILT:-1}" = "0" ]; then
    WEST_BIN=/opt/zephyr-venv/bin/west
else
    WEST_BIN="$TRUSTED/tools/west_prebuilt.py"
fi

CH_FAKE_OUTPUT_FAULTS="$FAULTS_MODE" CH_DIR="$STAGE" PG_WORK="$WORK" WEST_PYTHON="$WEST_BIN" \
    bash "$TRUSTED/tools/run_segments.sh" "$SEED" --serial >"$RUN_LOG" 2>&1
seg_rc=$?
cat "$RUN_LOG"

# run_segments builds plant, then the participant's channel, then net and hmi, and exits at the
# first failed build, before it starts Renode. Only a missing channel ELF next to a good plant is
# the participant's build failure; without a trusted ELF validate.py finds no logs and voids the run.
elf() { [ -f "$WORK/apps/$1/build/zephyr/zephyr.elf" ]; }
if elf plant && ! elf ref_ch; then
    if [ -f "$WORK/ref_ch.build.log" ]; then
        cp "$WORK/ref_ch.build.log" "$OUT/build.log"
    else
        : > "$OUT/build.log"
    fi
    python3 "$TRUSTED/tools/build_failure_report.py" "$OUT" "$OUT/build.log"
    exit 1
fi
if [ "$seg_rc" -ne 0 ]; then
    echo "run_segments exited $seg_rc; validate.py decides whether its logs can be judged" >&2
fi

python3 "$TRUSTED/tools/validate.py" "$WORK" -o "$OUT"
exit $?
