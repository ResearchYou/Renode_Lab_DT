#!/usr/bin/env bash
# Determinism and cost of a 6-machine UART hub: experiment 3 (request/reply), quantum 100 us,
# 20 virtual seconds, twice with SetGlobalSerialExecution and once without.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="${OUT:-/tmp/det}"; mkdir -p "$OUT"
west build -p always -b stm32f4_disco -d "$OUT/build" "$HERE/node" >"$OUT/build.log" 2>&1 || { tail -30 "$OUT/build.log"; exit 1; }
run() {  # name serial
    local d="$OUT/$1"; mkdir -p "$d"
    python3 "$HERE/gen_resc.py" --machines 6 --experiment 3 --quantum-us 100 --seconds 20 \
        --elf "$OUT/build/zephyr/zephyr.elf" --out-dir "$d" >/dev/null
    if [[ "$2" == 1 ]]; then sed -i 's|^emulation RunFor|emulation SetGlobalSerialExecution true\nemulation RunFor|' "$d/spike.resc"; fi
    /usr/bin/time -v timeout 900 renode --disable-xwt --console "$d/spike.resc" >"$d/renode.out" 2>"$d/time.txt" || true
    echo "DET run=$1 serial=$2 wall=$(grep 'Elapsed (wall' "$d/time.txt" | awk '{print $NF}') rss_kb=$(grep 'Maximum resident' "$d/time.txt" | awk '{print $NF}') last_t=$(grep -ho 't=[0-9]*' "$d"/n0.log | tail -1)"
}
run serial-a 1
run serial-b 1
run threaded 0
for n in 0 1 2 3 4 5; do
    if cmp -s "$OUT/serial-a/n$n.log" "$OUT/serial-b/n$n.log"; then echo "DET node=$n serial identical"; else echo "DET node=$n serial DIFFER"; fi
done
