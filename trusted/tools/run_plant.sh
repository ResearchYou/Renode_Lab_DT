#!/usr/bin/env bash
# Build both apps, run plant + fake channel under Renode and check the dump.
#
#     trusted/tools/run_plant.sh         # exit 0 only if check_plant.py accepts the run
set -euo pipefail

TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WORK="${PG_WORK:-/tmp/pg}"
WEST="${WEST_PYTHON:-west}"

rm -rf "$WORK"
mkdir -p "$WORK/dump"
cp -r "$TRUSTED/plant" "$WORK/plant"
cp -r "$TRUSTED/fake_ch" "$WORK/fake_ch"
cp -r "$TRUSTED/common" "$WORK/common"
cp -r "$TRUSTED/node_common" "$WORK/node_common"

build() {
    local app="$1"
    shift
    local extra=()
    # Extra arguments are CMake arguments: west wants them after the source directory and "--".
    if [ "$#" -gt 0 ]; then
        extra=(-- "$@")
    fi
    if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/$app/build" "$WORK/$app" "${extra[@]}" \
        >"$WORK/$app.build.log" 2>&1; then
        echo "build of $app failed:" >&2
        grep -E "error:|undefined reference" "$WORK/$app.build.log" >&2 || tail -n 20 "$WORK/$app.build.log" >&2
        exit 1
    fi
}

build plant
build fake_ch -DPG_FAKE_OUTPUT_FAULTS=ON

python3 "$TOOLS/gen_resc_plant.py" --plant "$WORK/plant/build/zephyr/zephyr.elf" \
    --fake "$WORK/fake_ch/build/zephyr/zephyr.elf" --out-dir "$WORK/dump"

set +e
timeout 900 /usr/bin/time -v renode --disable-xwt --console --plain \
    --pid-file "$WORK/renode.pid" "$WORK/dump/plant.resc" \
    >"$WORK/renode.out" 2>"$WORK/renode.err"
renode_status=$?
set -e
grep -E "Elapsed \(wall clock\)|Maximum resident" "$WORK/renode.err" | sed 's/^[[:space:]]*//' || true
if [ "$renode_status" -ne 0 ]; then
    echo "renode exited with $renode_status, last output:" >&2
    tail -n 20 "$WORK/renode.err" >&2
    exit 1
fi

status=0
python3 "$TOOLS/check_plant.py" "$WORK" || status=$?
if [ "$status" -ne 0 ]; then
    for f in n2.log n3.log; do
        echo "--- $f (last 15 lines):" >&2
        tail -n 15 "$WORK/dump/$f" >&2
    done
fi
if [ -n "${PG_DUMP_OUT:-}" ]; then
    mkdir -p "$PG_DUMP_OUT/dump"
    cp "$WORK/dump/n2.log" "$WORK/dump/n3.log" "$WORK/dump/plant.resc" "$PG_DUMP_OUT/dump/"
    cp "$WORK/renode.err" "$PG_DUMP_OUT/"
    grep -E "^(EVT|IO) " "$WORK/dump/n2.log" | head -20 >&2 || true
    grep -c "stroke_done" "$WORK/dump/n2.log" >&2 || true
fi
exit "$status"