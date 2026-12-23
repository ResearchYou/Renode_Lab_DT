#!/usr/bin/env bash
# QuakeNet qn-02 smoke: n7 with test stations S2 and S4 for 40 virtual s, then check_n7.py.
#
#     bash tools/run_n7.sh SEED      # exit 0 only if all four check lines PASS
#
# 1. generates seed SEED (quake_gen.py --out <work>/run);
# 2. builds n7 and teststation (west, image renode-lab/base:zephyr4.4.1-renode1.16.1);
# 3. runs n7 + scripted S2 and S4 for 40 virtual s with F4 and F5 on. The drawn origin is
#    18-22 s, so origin + 3 s is 21-25 s and the 1 s F5 window (5 beacons) is inside the
#    run; the drawn origin is used unchanged. S4's scripted PICK is at 5 s (F4); S2's is
#    at 5 s too and lands harmlessly in its own empty slot 2. n7's table is written by
#    tools/gen_resc.py into its flash (n7_table.bin): origin from truth.json, f4/f5 on.
# 4. tools/check_n7.py <work>/run/n7.log <work>/run/truth.json prints the four lines.
#
# Work dir: $QN_WORK (default /tmp/qn02-smoke). Prints wall time and peak memory of the
# Renode run (/usr/bin/time -v).
set -euo pipefail

if [ "$#" -ne 1 ]; then
    echo "usage: $0 SEED" >&2
    exit 2
fi
SEED="$1"

TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WORK="${QN_WORK:-/tmp/qn02-smoke}"
WEST="${WEST_PYTHON:-west}"
SECONDS_VIRT=40
PICK_MS=5000
RENODE_TIMEOUT="${RENODE_TIMEOUT:-1200}"

rm -rf "$WORK"
mkdir -p "$WORK/apps" "$WORK/run"
cp -r "$TRUSTED/common" "$WORK/apps/common"
for app in n7 teststation; do
    cp -r "$TRUSTED/$app" "$WORK/apps/$app"
done
cp -r "$TRUSTED/renode" "$WORK/apps/renode"

echo "== generate seed $SEED"
python3 "$TRUSTED/gen/quake_gen.py" --seed "$SEED" --out "$WORK/run" --seconds "$SECONDS_VIRT"

build() {
    local app="$1"
    if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/apps/$app/build" "$WORK/apps/$app" \
        >"$WORK/$app.build.log" 2>&1; then
        echo "build of $app failed:" >&2
        grep -E "error:|undefined reference" "$WORK/$app.build.log" >&2 || tail -n 20 "$WORK/$app.build.log" >&2
        exit 1
    fi
}

echo "== build n7 and teststation"
build n7
build teststation

python3 "$TOOLS/gen_resc.py" --n7 "$WORK/apps/n7/build/zephyr/zephyr.elf" \
    --teststation "$WORK/apps/teststation/build/zephyr/zephyr.elf" \
    --stations 2,4 --truth "$WORK/run/truth.json" --f5 --f4 --pick-ms "$PICK_MS" \
    --seconds "$SECONDS_VIRT" --out-dir "$WORK/run"

echo "== renode ($SECONDS_VIRT virtual s, S2+S4+n7, F4+F5)"
rc=0
timeout "$RENODE_TIMEOUT" /usr/bin/time -v -o "$WORK/run/time.txt" \
    renode --disable-xwt --console "$WORK/run/quakenet.resc" \
    >"$WORK/run/console.log" 2>&1 || rc=$?
sed -i 's/\x1b\[[0-9;]*m//g' "$WORK/run/console.log"
wall_s=$(awk -F': ' '/^[[:space:]]*Elapsed \(wall clock\)/{split($2,a,":"); n=length(a); print a[n-2]*3600+a[n-1]*60+a[n]}' "$WORK/run/time.txt" 2>/dev/null || echo 0)
mem_kib=$(sed -n 's/^[[:space:]]*Maximum resident set size (kbytes): //p' "$WORK/run/time.txt" | head -1)
echo "renode exit=$rc wall_s=$wall_s peak_kib=${mem_kib:-0}"
if [ ! -s "$WORK/run/n7.log" ]; then
    echo "no n7.log; console tail:" >&2
    tail -20 "$WORK/run/console.log" >&2
    exit 1
fi

status=0
python3 "$TOOLS/check_n7.py" "$WORK/run/n7.log" "$WORK/run/truth.json" || status=$?
if [ "$status" -ne 0 ]; then
    echo "--- n7.log lines: $(wc -l < "$WORK/run/n7.log"), PICK/F4/HEARTBEAT lines:" >&2
    grep -E "PICK|fault F4|HEARTBEAT" "$WORK/run/n7.log" | head -20 >&2
    echo "--- n2.log:" >&2
    tail -5 "$WORK/run/n2.log" 2>/dev/null >&2 || true
    echo "--- n4.log:" >&2
    tail -5 "$WORK/run/n4.log" 2>/dev/null >&2 || true
fi
exit "$status"