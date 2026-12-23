#!/usr/bin/env bash
# Build plant, fake_ch, net and hmi once, run segments P, N and E (each in its own work dir) and
# check the n3 injection log of N and the n4 HMI log of P (ps-02c).
#
#     trusted/tools/run_segments.sh SEED            # the three Renode processes start together
#     trusted/tools/run_segments.sh SEED --serial   # the same three, one after another
#
# P: 25 virtual s, n2 + fake channel n0 + hmi n4 on cellnet (no n3), H1 table in n4, no F table.
# N: 25 virtual s (V1 is in 21-25 s), as run_net.sh plus n4 with an empty table.
# E: 20 virtual s, n2 + fake channel n0 only, no tables.
# CH_DIR=<app dir> (ps-03e): build that Zephyr app instead of fake_ch and run its ELF as n0 and
# n1 (channel A and B), every segment as above; without CH_DIR the run is unchanged.
# Each segment's work dir is $PG_WORK/<seg> (default /tmp/pg/<seg>), its logs $PG_WORK/<seg>/dump.
# Prints per-segment wall time and peak memory (from /usr/bin/time -v), the total wall time,
# "inject: PASS|FAIL" for N, "hmi: PASS|FAIL" for P, "operator P/E: PASS|FAIL" (check_operator.py),
# "x1: PASS|FAIL" for E and "strokes_P=<n>"; exit 0 only if all checks pass.
set -euo pipefail

SERIAL=0
if [ "$#" -eq 2 ] && [ "$2" = "--serial" ]; then
    SERIAL=1
elif [ "$#" -ne 1 ]; then
    echo "usage: $0 SEED [--serial]" >&2
    exit 2
fi
SEED="$1"

TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WORK="${PG_WORK:-/tmp/pg}"
WEST="${WEST_PYTHON:-west}"

rm -rf "$WORK"
mkdir -p "$WORK/dump" "$WORK/apps"
cp -r "$TRUSTED/common" "$WORK/apps/common"
cp -r "$TRUSTED/node_common" "$WORK/apps/node_common"
for app in plant fake_ch net hmi; do
    cp -r "$TRUSTED/$app" "$WORK/apps/$app"
done

build() {
    local app="$1"
    shift
    local extra=()
    if [ "$#" -gt 0 ]; then
        extra=(-- "$@")
    fi
    if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/apps/$app/build" "$WORK/apps/$app" "${extra[@]}" \
        >"$WORK/$app.build.log" 2>&1; then
        echo "build of $app failed:" >&2
        grep -E "error:|undefined reference" "$WORK/$app.build.log" >&2 || tail -n 20 "$WORK/$app.build.log" >&2
        exit 1
    fi
}

CH_DIR="${CH_DIR:-}"

build plant
if [ -n "$CH_DIR" ]; then
    # The reference app is outside trusted/ (its sources are in $CH_DIR); its own CMakeLists
    # lists its sources, so no include path leaves the app directory. A fake_ch channel gets
    # its 15/16/17 s OUTPUT faults on (CH_FAKE_OUTPUT_FAULTS=auto|on|off); the goal-check fake
    # run passes CH_DIR=trusted/fake_ch, which enables them unless CH_FAKE_OUTPUT_FAULTS=off.
    cp -r "$CH_DIR" "$WORK/apps/ref_ch"
    faults_mode="${CH_FAKE_OUTPUT_FAULTS:-auto}"
    if [ "$faults_mode" = "auto" ]; then
        case "$(basename "${CH_DIR%/}")" in
            fake_ch) faults_mode=on ;;
            *) faults_mode=off ;;
        esac
    fi
    case "$faults_mode" in
        1|on|ON|true|yes) build ref_ch -DPG_FAKE_OUTPUT_FAULTS=ON ;;
        *) build ref_ch ;;
    esac
else
    build fake_ch
fi
build net
build hmi

PLANT_ELF="$WORK/apps/plant/build/zephyr/zephyr.elf"
if [ -n "$CH_DIR" ]; then
    FAKE_ELF="$WORK/apps/ref_ch/build/zephyr/zephyr.elf"
else
    FAKE_ELF="$WORK/apps/fake_ch/build/zephyr/zephyr.elf"
fi
NET_ELF="$WORK/apps/net/build/zephyr/zephyr.elf"
HMI_ELF="$WORK/apps/hmi/build/zephyr/zephyr.elf"

# Native host test gate (ps-05, check native-suite): run the app's tests/ Makefile on gcc when
# the channel app has one (the reference firmware does); fake_ch trusts its own stand-in and
# falls back to the repo's graded reference gate. The result is the trusted count file
# native_suite.log ("NATIVE_SUITE passed=<n> failed=<n> rc=<n>"), never a firmware log line.
run_native_suite() {
    local src="$1" out rc=1 p=0 f=0
    if [ ! -f "$src/Makefile" ]; then
        echo "NATIVE_SUITE passed=0 failed=0 rc=127" >"$WORK/native_suite.log"
        return 0
    fi
    out="$WORK/native_suite.out"
    if (cd "$src" && make -s >"$WORK/native_suite.build" 2>&1 && ./test_gate) >"$out" 2>&1; then
        rc=0
    else
        rc=$?
    fi
    p=$(sed -n 's/.*SUMMARY pass=\([0-9]*\) fail=\([0-9]*\).*/\1/p' "$out" | tail -1)
    f=$(sed -n 's/.*SUMMARY pass=\([0-9]*\) fail=\([0-9]*\).*/\2/p' "$out" | tail -1)
    p=${p:-0}
    f=${f:-0}
    echo "NATIVE_SUITE passed=$p failed=$f rc=$rc" >"$WORK/native_suite.log"
    return 0
}
if [ -n "$CH_DIR" ] && [ -f "$WORK/apps/ref_ch/tests/Makefile" ]; then
    run_native_suite "$WORK/apps/ref_ch/tests"
else
    rm -rf "$WORK/native_fallback"
    mkdir -p "$WORK/native_fallback"
    cp -r "$TRUSTED/../reference/firmware" "$WORK/native_fallback/firmware"
    run_native_suite "$WORK/native_fallback/firmware/tests"
fi
echo "native: $(cat "$WORK/native_suite.log")"

for seg in P N E; do
    mkdir -p "$WORK/$seg/dump"
    python3 "$TOOLS/generate_plan.py" --seed "$SEED" --segment "$seg" >"$WORK/$seg/dump/plan.jsonl"
done
python3 "$TOOLS/gen_resc_hmi.py" --plant "$PLANT_ELF" --fake "$FAKE_ELF" --hmi "$HMI_ELF" \
    --seed "$SEED" --out-dir "$WORK/P/dump"
python3 "$TOOLS/gen_resc_net.py" --plant "$PLANT_ELF" --fake "$FAKE_ELF" --net "$NET_ELF" \
    --hmi "$HMI_ELF" --seed "$SEED" --out-dir "$WORK/N/dump"
python3 "$TOOLS/gen_resc_hmi.py" --plant "$PLANT_ELF" --fake "$FAKE_ELF" --hmi "$HMI_ELF" \
    --seed "$SEED" --out-dir "$WORK/E/dump" --no-hmi --seconds 20 >/dev/null


run_segment() {
    local seg="$1"
    case "$seg" in
        P) resc="$WORK/P/dump/hmi.resc" ;;
        N) resc="$WORK/N/dump/net.resc" ;;
        E) resc="$WORK/E/dump/e.resc" ;;
    esac
    local t0 t1 rc=0
    t0=$(date +%s%N)
    timeout 1200 /usr/bin/time -v renode --disable-xwt --console --plain \
        --pid-file "$WORK/$seg/renode.pid" "$resc" \
        >"$WORK/$seg/renode.out" 2>"$WORK/$seg/renode.err" || rc=$?
    t1=$(date +%s%N)
    echo $(( (t1 - t0) / 1000000 )) >"$WORK/$seg/wall_ms"
    return "$rc"
}

PIDS=()
START_NS=$(date +%s%N)
if [ "$SERIAL" -eq 1 ]; then
    for seg in P N E; do
        if ! run_segment "$seg"; then
            echo "segment $seg: renode failed, last output:" >&2
            tail -n 20 "$WORK/$seg/renode.err" >&2
            exit 1
        fi
    done
else
    for seg in P N E; do
        run_segment "$seg" &
        PIDS+=("$!")
    done
    failed=0
    for i in 0 1 2; do
        if ! wait "${PIDS[$i]}"; then
            seg=$(echo "P N E" | cut -d' ' -f$((i + 1)))
            echo "segment $seg: renode failed, last output:" >&2
            tail -n 20 "$WORK/$seg/renode.err" >&2
            failed=1
        fi
    done
    [ "$failed" -eq 0 ] || exit 1
fi
END_NS=$(date +%s%N)

for seg in P N E; do
    wall="$(cat "$WORK/$seg/wall_ms") ms"
    mem=$(sed -n 's/^[[:space:]]*Maximum resident set size (kbytes): //p' "$WORK/$seg/renode.err" | head -1)
    echo "segment $seg: wall=$wall peak_kib=$mem"
done
echo "total wall: $(( (END_NS - START_NS) / 1000000 )) ms"

status=0
# operator and x1 go to stderr on failure and always on stdout, so the with-raw options do not
# stop either; the self-test of the check runs offline for the report.
python3 "$TOOLS/check_inject.py" "$WORK/N/dump/plan.jsonl" "$WORK/N/dump/n3.log" || status=1
python3 "$TOOLS/check_hmi.py" "$WORK/P/dump/plan.jsonl" "$WORK/P/dump/n4.log" || status=1
if ! python3 "$TOOLS/check_operator.py" "$WORK/P/dump" P "$WORK/P/dump/plan.jsonl"; then
    status=1
fi
if ! python3 "$TOOLS/check_operator.py" "$WORK/E/dump" E "$WORK/E/dump/plan.jsonl"; then
    status=1
fi
strokes=$(grep -c '^EVT [0-9]* stroke_done' "$WORK/P/dump/n2.log" 2>/dev/null || true)
echo "strokes_P=$((strokes + 0))"
if [ "$status" -ne 0 ]; then
    for f in "$WORK/N/dump/n3.log" "$WORK/P/dump/n4.log" "$WORK/E/dump/n2.log"; do
        [ -f "$f" ] || continue
        echo "--- $f (last 15 lines):" >&2
        tail -n 15 "$f" >&2
    done
fi
exit "$status"