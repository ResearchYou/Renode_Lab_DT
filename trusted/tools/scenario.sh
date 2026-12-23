#!/usr/bin/env bash
# Full-plan VoltChain run (41 virtual s) with the test BMU or BMU_DIR, then the section 8
# protocol checks.
#
#     trusted/tools/scenario.sh           # exit 0 only if check_bms.py accepts every protocol check
#
# Same work directory rules as smoke.sh: /tmp/vc by default, wiped first. BMU_DIR selects the
# BMU app to build (default: the trusted test BMU), as in smoke.sh.
set -euo pipefail

TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WORK="${VC_WORK:-/tmp/vc}"
WEST="${WEST_PYTHON:-west}"
SECONDS_RUN="${VC_SECONDS:-41}"

[ -n "${VC_RUN_ID:-}" ] && WORK="${WORK%-*}-${VC_RUN_ID}"
rm -rf "$WORK"
mkdir -p "$WORK"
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

FAILED=0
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
for app in cmu pdu bmu; do
    build "$app"
done
[ "$FAILED" -ne 0 ] && exit 1

"$TOOLS/gen_resc.py" --cmu "$WORK/cmu/build/zephyr/zephyr.elf" --pdu "$WORK/pdu/build/zephyr/zephyr.elf" \
    --bmu "$WORK/bmu/build/zephyr/zephyr.elf" --physics --seconds "$SECONDS_RUN" --out-dir "$WORK/dump"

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

cp "$WORK/dump/n0.log" "$WORK/output-bmu.log" 2>/dev/null || true
mkdir -p "$WORK/output"
cp "$WORK"/dump/n*.log "$WORK/output/" 2>/dev/null || true
python3 "$TOOLS/check_bms.py" "$WORK/dump"