#!/usr/bin/env bash
# UnderDeck entrypoint: stage the participant firmware under /tmp, overwrite the interface
# headers with the trusted copies, run the trusted host suite, build with west, draw the
# simulation seed after the build, fly 50 virtual seconds, and validate the plant evidence.
# Exits 0 only when all 14 checks pass; a build failure still writes results.json and
# report.html with build.ok=false and the compiler errors, without starting Renode.
set -uo pipefail

FIRMWARE_DIR=/workspace/firmware
SEED_DIR=/workspace/firmware_seed
TRUSTED=/workspace/trusted
OUT=/workspace/output
WORK=/tmp/qd
QUAD_LEVEL="${QUAD_LEVEL:-2}"
export QUAD_LEVEL
STAGE_ROOT=/tmp/qd-stage
BUILD=/tmp/qd-build
RUN=/tmp/run
UART_OUT=/tmp/out

mkdir -p "$OUT"
rm -f "$OUT/results.json" "$OUT/report.html" "$OUT/build.log"
rm -rf "$OUT/logs" "$WORK" "$STAGE_ROOT" "$BUILD" "$RUN" "$UART_OUT"
mkdir -p "$WORK" "$STAGE_ROOT" "$RUN" "$UART_OUT" "$OUT/logs"

if [ ! -f "$FIRMWARE_DIR/CMakeLists.txt" ]; then
    echo "no participant firmware under $FIRMWARE_DIR; using $SEED_DIR" >&2
    FIRMWARE_DIR="$SEED_DIR"
fi

STAGE="$STAGE_ROOT/fw"
cp -r "$FIRMWARE_DIR" "$STAGE"
mkdir -p "$STAGE/include"
for h in "$TRUSTED"/native/include/*.h; do
    base="$(basename "$h")"
    cp "$h" "$STAGE/include/$base"
    if [ -f "$STAGE/src/$base" ]; then
        cp "$h" "$STAGE/src/$base"
    fi
done

# Trusted host suite against the staged module sources (writes $WORK/native_suite.log).
bash "$TRUSTED/native/run_native.sh" "$STAGE" "$WORK"
NATIVE_LINE="native: $(head -n 1 "$WORK/native_suite.log" 2>/dev/null || true)"

# Build the participant firmware (fixed 2 kHz tick, stm32f4_disco).
build_start=$(date +%s)
west build -p always -b stm32f4_disco -d "$BUILD" "$STAGE" >"$WORK/build.log" 2>&1
build_rc=$?
build_end=$(date +%s)
echo $((build_end - build_start)) > "$WORK/build_seconds.txt"
if [ "$build_rc" -eq 0 ] && [ ! -f "$BUILD/zephyr/zephyr.elf" ]; then
    build_rc=1
    echo "error: west build produced no zephyr.elf" >>"$WORK/build.log"
fi
echo "$build_rc" > "$WORK/build.rc"
cp "$WORK/build.log" "$OUT/build.log"

if [ "$build_rc" -ne 0 ]; then
    echo "============================================"
    echo "  UnderDeck: altitude hold flight controller"
    echo "============================================"
    echo "$NATIVE_LINE"
    echo "firmware build failed (rc=$build_rc):"
    grep -E "error:|undefined reference" "$WORK/build.log" | head -20 || tail -20 "$WORK/build.log"
else
    if [ -n "${QUAD_SEED:-}" ]; then
        SEED="$QUAD_SEED"
    else
        SEED="$(python3 -c 'import random; print(random.SystemRandom().randrange(1, 2000000000))')"
    fi
    SEED2="$(python3 "$TRUSTED/tools/seed_pair.py" "$SEED")"
    echo "level=$QUAD_LEVEL seed=$SEED - replay this evaluation with QUAD_SEED=$SEED"
    echo "============================================"
    echo "  UnderDeck: altitude hold flight controller"
    echo "============================================"
    echo "$NATIVE_LINE"
    echo "QUAD_SEED=$SEED"
    echo "$SEED" > "$WORK/seed.txt"
    echo "$SEED $SEED2" > "$WORK/seeds.txt"

    for flight in 1 2; do
        if [ "$flight" = "1" ]; then
            FSEED="$SEED"
        else
            FSEED="$SEED2"
        fi
        FDIR="$WORK/flight$flight"
        mkdir -p "$FDIR" "$OUT/logs/flight$flight"
        rm -f "$RUN/plant.csv" "$RUN/events.log" "$UART_OUT/uart.txt"
        echo "$FSEED" > "$FDIR/seed.txt"
        echo "flight=$flight seed=$FSEED"
        python3 "$TRUSTED/tools/gen_resc.py" "$FSEED" 50 "$BUILD/zephyr/zephyr.elf" "$RUN"
        renode_rc=0
        timeout 1200 renode --disable-xwt --console -e "include @$RUN/run.resc" \
            </dev/null >/tmp/renode-raw.txt 2>&1 || renode_rc=$?
        echo "$renode_rc" > "$FDIR/renode.rc"
        sed 's/\x1b\[[0-9;]*m//g' /tmp/renode-raw.txt >"$FDIR/renode.txt"
        if [ -f "$RUN/plant.csv" ]; then
            cp "$RUN/plant.csv" "$FDIR/plant.csv"
            cp "$RUN/plant.csv" "$OUT/logs/flight$flight/plant.csv"
        fi
        if [ -f "$RUN/events.log" ]; then
            cp "$RUN/events.log" "$FDIR/events.log"
            cp "$RUN/events.log" "$OUT/logs/flight$flight/events.log"
        fi
        if [ -f "$UART_OUT/uart.txt" ]; then
            cp "$UART_OUT/uart.txt" "$FDIR/uart.txt"
            cp "$UART_OUT/uart.txt" "$OUT/logs/flight$flight/uart.txt"
        fi
        grep -E "PLANT: (start|end|LATENCY)" "$FDIR/renode.txt" || true
    done
fi

python3 "$TRUSTED/tools/validate.py" "$WORK" --output "$OUT"
exit $?
