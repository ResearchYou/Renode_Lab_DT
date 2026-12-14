#!/usr/bin/env bash
# Build both apps, run the scenario under Renode and check the node logs.
#
#     trusted/tools/smoke.sh            # exit 0 only if check_smoke.py accepts the run
#
# The work directory defaults to /tmp/aql and is wiped first, so the firmware tree may be
# mounted read-only.
set -euo pipefail

TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WORK="${AQL_WORK:-/tmp/aql}"
WEST="${WEST_PYTHON:-west}"

rm -rf "$WORK"
mkdir -p "$WORK"
cp -r "$TRUSTED/field_node" "$WORK/field_node"
cp -r "$TRUSTED/test_master" "$WORK/test_master"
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
        exit 1
    fi
}

build field_node
build test_master

"$TOOLS/gen_resc.py" --plc "$WORK/test_master/build/zephyr/zephyr.elf" \
    --node "$WORK/field_node/build/zephyr/zephyr.elf" --faults full --seconds 30 --out-dir "$WORK/dump"

set +e
timeout 900 /usr/bin/time -v renode --disable-xwt --console --plain \
    --pid-file "$WORK/renode.pid" "$WORK/dump/aqualine.resc" \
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

cp "$WORK/dump/n0.log" "$WORK/output-master.log"
grep -E "^M .*(TIMEOUT|NO_EXC|EXC)" "$WORK/dump/n0.log" | grep -v "exc=1" | sed 's/^/master: /' || true

status=0
"$TOOLS/check_smoke.py" "$WORK/dump" >"$WORK/check.json" || status=$?
cat "$WORK/check.json"
if [ "$status" -ne 0 ]; then
    for unit in 1 2 3 4 5; do
        echo "--- n$unit.log (last 20 lines):" >&2
        tail -n 20 "$WORK/dump/n$unit.log" >&2
    done
fi
exit "$status"