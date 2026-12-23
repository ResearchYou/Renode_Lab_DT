#!/usr/bin/env bash
# PressGuard entrypoint: build the participant channel firmware in /workspace/firmware, run
# the three Renode segments P, N and E serially with seed PG_SEED (default 1), validate the
# trusted logs, and write /workspace/output/results.json and report.html.
#
# Exits 0 only when all 15 checks pass. A firmware that does not compile writes results.json
# with build.ok=false and report.html with the compiler errors, and fails without Renode.
set -uo pipefail

FIRMWARE_DIR=/workspace/firmware
SEED_DIR=/workspace/firmware_seed
TRUSTED=/workspace/trusted
OUT=/workspace/output
WORK=/tmp/pg
SEED="${PG_SEED:-1}"
STAGE_ROOT=/tmp/pg-stage
RUN_LOG=/tmp/pg-run.log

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

# Stage the firmware under /tmp because the participant tree may be read-only. When the app
# has no host tests/Makefile (the pre-ps07 fake_ch seed), add the trusted fallback gate in
# ../tests so run_segments.sh does not need reference/ (which is not in the image); the fake
# channel seed also keeps its scripted OUTPUT faults on, as in the ps05 fake run.
if [ -f "$FIRMWARE_DIR/tests/Makefile" ]; then
    STAGE="$STAGE_ROOT/fw"
    FAULTS_MODE="${CH_FAKE_OUTPUT_FAULTS:-off}"
else
    STAGE="$STAGE_ROOT/fake_ch"
    FAULTS_MODE="${CH_FAKE_OUTPUT_FAULTS:-on}"
fi
mkdir -p "$STAGE_ROOT"
cp -r "$FIRMWARE_DIR" "$STAGE"
if [ ! -f "$STAGE/tests/Makefile" ]; then
    mkdir -p "$STAGE/tests"
    cp "$TRUSTED/tools/native_fallback/Makefile" \
       "$TRUSTED/tools/native_fallback/test_gate.c" "$STAGE/tests/"
fi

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

# A missing app ELF means the build failed (run_segments exits at the first failed build,
# before generating the .resc files or starting Renode).
build_ok=1
for app in plant ref_ch net hmi; do
    if [ ! -f "$WORK/apps/$app/build/zephyr/zephyr.elf" ]; then
        build_ok=0
    fi
done
if [ "$build_ok" -ne 1 ]; then
    if [ -f "$WORK/ref_ch.build.log" ]; then
        cp "$WORK/ref_ch.build.log" "$OUT/build.log"
    else
        : > "$OUT/build.log"
    fi
    python3 "$TRUSTED/tools/build_failure_report.py" "$OUT" "$OUT/build.log"
    exit 1
fi
if [ "$seg_rc" -ne 0 ]; then
    echo "run_segments exited $seg_rc; validating whatever logs it left" >&2
fi

python3 "$TRUSTED/tools/validate.py" "$WORK" -o "$OUT"
exit $?
