#!/usr/bin/env bash
# Build the field node and a PLC firmware tree, run the scenario under Renode, keep the logs.
#
#     trusted/tools/run_plc.sh reference/firmware full 30 /tmp/plc
#
# The PLC's own host tests run first and stop the run when they fail. The work directory is
# wiped first, so the firmware tree may be mounted read-only.
set -euo pipefail

if [ "$#" -ne 4 ]; then
    echo "usage: run_plc.sh <plc_dir> <faults none|core|full> <seconds> <work>" >&2
    exit 2
fi
PLC_DIR="$(cd "$1" && pwd)"
FAULTS="$2"
SECONDS_RUN="$3"
WORK="$4"
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WEST="${WEST_PYTHON:-west}"

case "$FAULTS" in
none | core | full) ;;
*)
    echo "faults must be none, core or full: $FAULTS" >&2
    exit 2
    ;;
esac

# The participant gate first: a PLC that fails it is not worth a Renode run.
if ! bash "$PLC_DIR/tests/run.sh"; then
    echo "host tests of $PLC_DIR failed, not running Renode" >&2
    exit 1
fi

rm -rf "$WORK"
mkdir -p "$WORK"
cp -r "$TRUSTED/field_node" "$WORK/field_node"
cp -r "$TRUSTED/common" "$WORK/common"
cp -r "$PLC_DIR" "$WORK/plc"
mkdir -p "$WORK/dump"

build() {
    local app="$1"
    if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/$app/build" "$WORK/$app" \
        >"$WORK/$app.build.log" 2>&1; then
        echo "build of $app failed:" >&2
        if ! grep -E "error:|undefined reference" "$WORK/$app.build.log" >&2; then
            tail -n 20 "$WORK/$app.build.log" >&2
        fi
        exit 1
    fi
}

build field_node
build plc

"$TOOLS/gen_resc.py" --plc "$WORK/plc/build/zephyr/zephyr.elf" \
    --node "$WORK/field_node/build/zephyr/zephyr.elf" --faults "$FAULTS" --seconds "$SECONDS_RUN" \
    --out-dir "$WORK/dump"

set +e
timeout 900 /usr/bin/time -v renode --disable-xwt --console --plain \
    --pid-file "$WORK/renode.pid" "$WORK/dump/aqualine.resc" \
    >"$WORK/renode.out" 2>"$WORK/renode.err"
renode_status=$?
set -e
grep -E "Elapsed \(wall clock\)|Maximum resident" "$WORK/renode.err" | sed 's/^[[:space:]]*//' || true
if [ "$renode_status" -ne 0 ]; then
    echo "renode exited with $renode_status, last output:" >&2
    tail -n 20 "$WORK/renode.err" >&2
    exit 1
fi
cp "$WORK/dump/n0.log" "$WORK/output-plc.log"
echo "logs in $WORK/dump"