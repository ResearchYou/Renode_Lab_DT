#!/usr/bin/env bash
# Build the plant test firmware for MODE, run one Renode case and copy the evidence to OUTDIR.
# Usage: run_case.sh MODE SEED SECONDS OUTDIR
set -euo pipefail

MODE="${1:?usage: run_case.sh MODE SEED SECONDS OUTDIR}"
SEED="${2:?}"
SECONDS_VIRT="${3:?}"
OUT="${4:?}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(cd "$HERE/.." && pwd)"
BUILD="/tmp/build-m${MODE}"

mkdir -p "$OUT" /tmp/run /tmp/out
rm -f /tmp/run/plant.csv /tmp/run/events.log /tmp/out/uart.txt

west build -p always -b stm32f4_disco -d "$BUILD" "$TRUSTED/testfw" \
    -- -DCONFIG_TESTFW_MODE="$MODE" >"$BUILD.log" 2>&1 || {
    echo "testfw build failed (mode $MODE):"
    tail -40 "$BUILD.log"
    exit 1
}

python3 "$HERE/gen_resc.py" "$SEED" "$SECONDS_VIRT" "$BUILD/zephyr/zephyr.elf" /tmp/run

rc=0
timeout 1200 renode --disable-xwt --console -e "include @/tmp/run/run.resc" \
    </dev/null >/tmp/renode-raw.txt 2>&1 || rc=$?
sed 's/\x1b\[[0-9;]*m//g' /tmp/renode-raw.txt >"$OUT/renode.txt"

copy_out() {
    local src="$1" dst="$2"
    if [ -f "$src" ] && ! [ "$src" -ef "$dst" ]; then
        cp "$src" "$dst"
    fi
}
copy_out /tmp/run/plant.csv "$OUT/plant.csv"
copy_out /tmp/run/events.log "$OUT/events.log"
copy_out /tmp/out/uart.txt "$OUT/uart.txt"

if grep -qE "error executing|compilation errors|error CS[0-9]+|Unhandled exception" "$OUT/renode.txt"; then
    echo "Renode faults:"
    grep -E "error executing|compilation errors|error CS[0-9]+|Unhandled exception" "$OUT/renode.txt" | head -10
    exit 1
fi
if [ ! -f "$OUT/plant.csv" ]; then
    echo "no plant.csv written (renode rc=$rc)"
    tail -20 "$OUT/renode.txt"
    exit 1
fi
grep -E "PLANT: (start|end|LATENCY)" "$OUT/renode.txt" || true