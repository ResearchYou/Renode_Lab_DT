#!/usr/bin/env bash
# Build plant, fake_ch and net once, run segment N under Renode and check the injection log.
#
#     trusted/tools/run_net.sh SEED     # exit 0 only if check_inject.py accepts the run
#     trusted/tools/run_net.sh SEED --with-hmi   # also build and run n4 (empty table); n0 is still n0.log
set -euo pipefail

WITH_HMI=0
if [ "$#" -eq 2 ] && [ "$2" = "--with-hmi" ]; then
    WITH_HMI=1
elif [ "$#" -ne 1 ]; then
    echo "usage: $0 SEED [--with-hmi]" >&2
    exit 2
fi
SEED="$1"

TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WORK="${PG_WORK:-/tmp/pg}"
WEST="${WEST_PYTHON:-west}"

rm -rf "$WORK"
mkdir -p "$WORK/dump"
for app in plant fake_ch net; do
    cp -r "$TRUSTED/$app" "$WORK/$app"
done
cp -r "$TRUSTED/common" "$WORK/common"
cp -r "$TRUSTED/node_common" "$WORK/node_common"

build() {
    local app="$1"
    if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/$app/build" "$WORK/$app" \
        >"$WORK/$app.build.log" 2>&1; then
        echo "build of $app failed:" >&2
        grep -E "error:|undefined reference" "$WORK/$app.build.log" >&2 || tail -n 20 "$WORK/$app.build.log" >&2
        exit 1
    fi
}

build plant
build fake_ch
build net
HMI_ARG=()
if [ "$WITH_HMI" -eq 1 ]; then
    cp -r "$TRUSTED/hmi" "$WORK/hmi"
    build hmi
    HMI_ARG=(--hmi "$WORK/hmi/build/zephyr/zephyr.elf")
fi

python3 "$TOOLS/generate_plan.py" --seed "$SEED" --segment N >"$WORK/dump/plan.jsonl"
python3 "$TOOLS/gen_resc_net.py" --plant "$WORK/plant/build/zephyr/zephyr.elf" \
    --fake "$WORK/fake_ch/build/zephyr/zephyr.elf" --net "$WORK/net/build/zephyr/zephyr.elf" \
    "${HMI_ARG[@]}" --seed "$SEED" --out-dir "$WORK/dump"

set +e
timeout 1200 /usr/bin/time -v renode --disable-xwt --console --plain \
    --pid-file "$WORK/renode.pid" "$WORK/dump/net.resc" \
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
python3 "$TOOLS/check_inject.py" "$WORK/dump/plan.jsonl" "$WORK/dump/n3.log" || status=$?
if [ "$status" -ne 0 ]; then
    echo "--- n3.log (last 15 lines):" >&2
    tail -n 15 "$WORK/dump/n3.log" >&2
fi
exit "$status"