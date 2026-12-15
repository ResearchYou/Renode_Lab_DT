#!/usr/bin/env bash
# Build and boot the chain with no BMU traffic: proves the four CMUs address, forward and ping,
# and that the 200 us hold holds (18 forwarded PING frames on n1's own clock).
#
#     trusted/tools/chain.sh
set -euo pipefail

TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WORK="${VC_WORK:-/tmp/vc/chain}"
WEST="${WEST_PYTHON:-west}"

# the work tree is what ./smoke.sh also uses: copy the sources, never build in place
rm -rf "$WORK"
mkdir -p "$WORK"
for app in cmu pdu test_bmu; do
    cp -r "$TRUSTED/$app" "$WORK/$app"
done
cp -r "$TRUSTED/common" "$WORK/common"
APP_DIR="$WORK"
mkdir -p "$WORK/dump"

status=0
for app in cmu pdu test_bmu; do
    if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/$app/build" "$WORK/$app" \
        >"$WORK/$app.build.log" 2>&1; then
        echo "build of $app failed:" >&2
        grep -E "error:|undefined reference" "$WORK/$app.build.log" >&2 || tail -n 20 "$WORK/$app.build.log" >&2
        status=1
    fi
done
[ "$status" -ne 0 ] && exit 1

# the PDU stub keeps every line quiet and the test BMU only addresses and pings in 2 s
"$TOOLS/gen_resc.py" --cmu "$APP_DIR/cmu/build/zephyr/zephyr.elf" \
    --pdu "$APP_DIR/pdu/build/zephyr/zephyr.elf" --bmu "$APP_DIR/test_bmu/build/zephyr/zephyr.elf" \
    --physics --seconds 2 --out-dir "$WORK/dump"

set +e
timeout 600 /usr/bin/time -v renode --disable-xwt --console --plain \
    --pid-file "$WORK/renode.pid" "$WORK/dump/voltchain.resc" \
    >"$WORK/renode.out" 2>"$WORK/renode.err"
rc=$?
set -e
grep -E "Elapsed \(wall clock\)|Maximum resident" "$WORK/renode.err" | sed 's/^[[:space:]]*//' || true
[ "$rc" -eq 0 ] || { tail -n 20 "$WORK/renode.err" >&2; exit 1; }

"$TOOLS/check_chain.py" "$WORK/dump" || {
    for unit in 0 1 2 3 4; do
        echo "--- n$unit.log (last 20 lines):" >&2
        tail -n 20 "$WORK/dump/n$unit.log" >&2
    done
    echo "--- render:" >&2
    sed -n 40,80p "$WORK/dump/voltchain.resc" >&2
    exit 1
}