#!/usr/bin/env bash
# Build the SkyPatch gateway and test station, make the images, write the winter .resc
# (three stations, plan offers, the st-A/st-B/st-C power cuts and the final flash dumps) and
# run Renode (sp-06).
#
#     bash trusted/tools/run_winter.sh
#
# Work dir: $SP_WORK (default /tmp/sp-winter). Renode launch mode: $SP_RENODE_MODE
# (default hold, the sp06 table default). Outputs under $WORK/run: n3.log, n0.log..n2.log,
# driver.log (three DRV lines), flash.txt (12 FLASH blocks). Prints wall time and peak memory,
# the DRV cut lines, st-A's first GETs after its cut, the station done lines, the flash block
# count and "winter: PASS|FAIL"; exit 0 only on PASS.
set -euo pipefail

TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WORK="${SP_WORK:-/tmp/sp-winter}"
WEST="${WEST_PYTHON:-west}"
RENODE_TIMEOUT="${RENODE_TIMEOUT:-2400}"
MODE="${SP_RENODE_MODE:-hold}"

rm -rf "$WORK"
mkdir -p "$WORK/apps" "$WORK/images" "$WORK/run"
cp -r "$TRUSTED/common" "$WORK/apps/common"
for app in gateway teststation; do
    cp -r "$TRUSTED/$app" "$WORK/apps/$app"
done

build() {
    local app="$1"
    if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/apps/$app/build" "$WORK/apps/$app" \
        >"$WORK/$app.build.log" 2>&1; then
        echo "build of $app failed:" >&2
        grep -E "error:|undefined reference" "$WORK/$app.build.log" >&2 || tail -n 20 "$WORK/$app.build.log" >&2
        exit 1
    fi
}

build gateway
build teststation
bash "$TOOLS/make_images.sh" "$WORK/images" >"$WORK/images.txt"

GW_ELF="$WORK/apps/gateway/build/zephyr/zephyr.elf"
TS_ELF="$WORK/apps/teststation/build/zephyr/zephyr.elf"
GEN_ARGS=(--gateway "$GW_ELF" --station "$TS_ELF" --images "$WORK/images"
    --seconds "${WINTER_SECONDS:-120}" --out-dir "$WORK/run")
if [ "${WINTER_HOOK_ONLY:-1}" = 1 ]; then
    GEN_ARGS+=(--hook-only)
else
    GEN_ARGS+=(--slice-ms "${WINTER_SLICE_MS:-1}")
fi
python3 "$TOOLS/gen_resc_run.py" "${GEN_ARGS[@]}" >/dev/null

rc=0
t0=$(date +%s%N)
case "$MODE" in
    plain) renode_opts=(--plain); renode_hold=1 ;;
    hold)  renode_opts=(); renode_hold=1 ;;
    eof)   renode_opts=(); renode_hold=0 ;;
    *) echo "SP_RENODE_MODE must be plain, hold or eof (got '$MODE')" >&2; exit 2 ;;
esac
if [ "$renode_hold" = 1 ]; then
    timeout "$RENODE_TIMEOUT" /usr/bin/time -v -o "$WORK/run/time.txt" \
        renode --disable-xwt --console "${renode_opts[@]}" "$WORK/run/winter.resc" \
        < <(sleep 7200) >"$WORK/run/renode.out" 2>"$WORK/run/renode.err" || rc=$?
else
    timeout "$RENODE_TIMEOUT" /usr/bin/time -v -o "$WORK/run/time.txt" \
        renode --disable-xwt --console "${renode_opts[@]}" "$WORK/run/winter.resc" \
        </dev/null >"$WORK/run/renode.out" 2>"$WORK/run/renode.err" || rc=$?
fi
t1=$(date +%s%N)
wall_ms=$(( (t1 - t0) / 1000000 ))
mem=$(sed -n 's/^[[:space:]]*Maximum resident set size (kbytes): //p' "$WORK/run/time.txt" | head -1)
echo "wall_ms=$wall_ms peak_kib=${mem:-0}"
if [ "$rc" -ne 0 ]; then
    echo "renode exit $rc, last output:" >&2
    tail -n 20 "$WORK/run/renode.out" >&2
fi

echo "--- DRV"
cat "$WORK/run/driver.log"
echo "--- FLASH blocks: $(grep -c '^FLASH ' "$WORK/run/flash.txt" || true)"
echo "--- st-A GETs after cut"
python3 - "$WORK/run/driver.log" "$WORK/run/n3.log" <<'PY'
import re, sys
drv = open(sys.argv[1]).read().splitlines()
gw = open(sys.argv[2], errors="replace").read().splitlines()
cut_t = None
for line in drv:
    m = re.match(r"^DRV t=(\d+) CUT st=1\b", line)
    if m:
        cut_t = int(m.group(1)); break
offs = []
if cut_t is not None:
    for line in gw:
        m = re.match(r"^GW t=(\d+) rx GET st=1 .*\boff=(\d+)", line)
        if m and int(m.group(1)) > cut_t:
            offs.append((int(m.group(1)), int(m.group(2))))
for t, off in offs[:3]:
    print(f"st1_get_after_cut t={t} off={off}")
PY
echo "--- done"
status=0
for i in 0 1 2 3; do
    grep -E " st=[1-3] done " "$WORK/run/n$i.log" 2>/dev/null || true
done
done_count=$(grep -hE " st=[1-3] done bytes=[0-9]+ sha=ok" "$WORK/run"/n[012].log 2>/dev/null     | sed -n 's/.* st=\([1-3]\) done .*/\1/p' | sort -u | wc -l)
cut_count=$(grep -c '^DRV .* CUT ' "$WORK/run/driver.log" || true)
flash_count=$(grep -c '^FLASH ' "$WORK/run/flash.txt" || true)
if [ "$rc" -ne 0 ] || [ "$done_count" -ne 3 ] || [ "$cut_count" -ne 3 ] || [ "$flash_count" -ne 12 ]; then
    status=1
fi
echo "cut_lines=$cut_count flash_blocks=$flash_count done_stations=$done_count"
if [ "$status" -eq 0 ]; then
    echo "winter: PASS"
else
    echo "winter: FAIL"
fi
exit "$status"
