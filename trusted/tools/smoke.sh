#!/usr/bin/env bash
# Build the apps, run the scenario under Renode and check the node logs.
#
#     trusted/tools/smoke.sh              # full 20 s smoke, exit 0 only if check_smoke.py accepts it
#     trusted/tools/smoke.sh --chain      # 2 s chain only, no physics hub, exit 0 only with 4 modules
#
# The work directory defaults to /tmp/vc and is wiped first, so the tree may be mounted read-only.
set -euo pipefail

FAILED=0
if [ "${1:-}" = "--chain" ]; then
    MODE=chain
else
    MODE=smoke
fi
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WORK="${VC_WORK:-/tmp/vc}"
WEST="${WEST_PYTHON:-west}"

[ -n "${VC_RUN_ID:-}" ] && WORK="${WORK%-*}-${VC_RUN_ID}"
rm -rf "$WORK"
mkdir -p "$WORK"
LABEL="$(basename "$WORK")"
# BMU_DIR selects the BMU app to build (default: the trusted test BMU); it gets its own name
# `bmu` in the work directory so the ELF path below is the same for both.
BMU_SRC="$(cd "${BMU_DIR:-$TRUSTED/test_bmu}" && pwd)"
echo "bmu_dir=$BMU_SRC"
echo "work directory: $WORK"
for app in cmu pdu test_bmu; do
    cp -r "$TRUSTED/$app" "$WORK/$app"
done
cp -r "$BMU_SRC" "$WORK/bmu"
rm -rf "$WORK/bmu/build"
cp -r "$TRUSTED/common" "$WORK/common"
mkdir -p "$WORK/dump"

build() {
    local app="$1"
    if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/$app/build" "$WORK/$app" \
        >"$WORK/$app.build.log" 2>&1; then
        echo "build of $app failed:" >&2
        if ! grep -E "error:|undefined reference" "$WORK/$app.build.log" >&2; then
            tail -n 20 "$WORK/$app.build.log" >&2
        fi
        FAILED=1
    fi
}

# All three, so one report names every build problem at once.
build cmu
build pdu
build bmu
[ "$FAILED" -ne 0 ] && exit 1

if [ "$MODE" = chain ]; then
    "$TOOLS/gen_resc.py" --cmu "$WORK/cmu/build/zephyr/zephyr.elf" --pdu "$WORK/pdu/build/zephyr/zephyr.elf" \
        --bmu "$WORK/bmu/build/zephyr/zephyr.elf" --seconds 2 --out-dir "$WORK/dump"
else
    "$TOOLS/gen_resc.py" --cmu "$WORK/cmu/build/zephyr/zephyr.elf" --pdu "$WORK/pdu/build/zephyr/zephyr.elf" \
        --bmu "$WORK/bmu/build/zephyr/zephyr.elf" --physics --seconds 20 --out-dir "$WORK/dump"
fi

set +e
timeout 900 /usr/bin/time -v renode --disable-xwt --console --plain \
    --pid-file "$WORK/renode.pid" "$WORK/dump/voltchain.resc" \
    >"$WORK/renode.out" 2>"$WORK/renode.err"
renode_status=$?
set -e
wc -c <"$WORK/renode.out" | sed 's/^/renode output bytes: /'
grep -E "Elapsed \(wall clock\)|Maximum resident" "$WORK/renode.err" | sed 's/^[[:space:]]*//' || true
if [ "$renode_status" -ne 0 ]; then
    echo "renode exited with $renode_status, last output:" >&2
    tail -n 20 "$WORK/renode.err" >&2
    exit 1
fi

if [ "$MODE" = chain ]; then
    status=0
    for unit in 1 2 3 4; do
        tr -d '\r' <"$WORK/dump/n$unit.log" 2>/dev/null | grep -c "^ADDRESSED\$" | grep -qx 1 || {
            echo "chain: n$unit not addressed" >&2
            status=1
        }
    done
    for unit in 1 2 3 4; do
        grep -q "RSP cmd=6 addr=$unit st=$unit" "$WORK/dump/n0.log" 2>/dev/null || {
            echo "chain: no PING $unit answer with counter $unit" >&2
            status=1
        }
    done
    "$TOOLS/check_chain.py" "$WORK/dump" || status=1
    if [ "$status" -ne 0 ]; then
        for unit in 0 1 2 3 4; do
            echo "--- n$unit.log (last 20 lines):" >&2
            tail -n 20 "$WORK/dump/n$unit.log" >&2
            echo "--- n$unit.log (first 20 lines):" >&2
            head -n 20 "$WORK/dump/n$unit.log" >&2
        done
    else
        echo "chain: 4 modules addressed, PING counters 1..4"
    fi
    exit "$status"
fi

cp "$WORK/dump/n0.log" "$WORK/output-bmu.log" 2>/dev/null || true
mkdir -p "$WORK/output"
cp "$WORK"/dump/n*.log "$WORK/output/" 2>/dev/null || true
cp "$WORK/renode.out" "$WORK/renode.err" "$WORK/output/" 2>/dev/null || true
status=0
if [ "$BMU_SRC" = "$TRUSTED/test_bmu" ]; then
    "$TOOLS/check_smoke.py" "$WORK/dump" || status=$?
else
    "$TOOLS/check_smoke.py" --no-bench-script "$WORK/dump" || status=$?
fi
if [ "$status" -ne 0 ]; then
    for unit in 0 1 2 3 4 5; do
        echo "--- n$unit.log (last 20 lines):" >&2
        tail -n 20 "$WORK/dump/n$unit.log" >&2
    done
fi
exit "$status"