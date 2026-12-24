#!/usr/bin/env bash
# Build the SkyPatch gateway and test station once, make the images, run N test stations on the
# radio with the gateway for VIRT_S virtual seconds (default 15 + 35 N, so 50 for one station;
# settable from the environment)
# and check the transfer (sp-04a).
#
#     bash trusted/tools/run_gateway.sh N      # N = 1..3
#
# Renode's memory grows with virtual time (see trusted/README.md "Known issue: memory"), so
# VIRT_S is kept as small as the transfer allows: one 32 KB image is ~17.1 s of airtime at
# 1,920 B/s plus the pacing gaps, so the default is 50 s. check_transfer.py judges within
# VIRT_S: every 1 s window ends before it, and a transfer still running at VIRT_S is a FAIL
# that says so.
# Work dir: $SP_WORK (default /tmp/sp-gw). Prints the wall time and peak memory of the Renode
# run (/usr/bin/time -v), the check_transfer.py output and "transfer: PASS|FAIL"; exit 0 only
# on PASS. SP_RENODE_MODE=hold|plain|eof selects the Renode launch mode (default hold).
set -euo pipefail

# Print the default virtual seconds for N and exit (used by the tools tests).
if [ "$#" -eq 2 ] && [ "$1" = "--print-default-virt-s" ]; then
    if ! [[ "$2" =~ ^[123]$ ]]; then
        echo "usage: $0 --print-default-virt-s N   (N = 1..3)" >&2
        exit 2
    fi
    echo "$((15 + 35 * $2))"
    exit 0
fi
if [ "$#" -ne 1 ] || ! [[ "$1" =~ ^[123]$ ]]; then
    echo "usage: $0 N   (N = 1..3)" >&2
    exit 2
fi
N="$1"
VIRT_S="${VIRT_S:-$((15 + 35 * N))}"
if ! [[ "$VIRT_S" =~ ^[1-9][0-9]*$ ]]; then
    echo "VIRT_S must be a positive integer (got '$VIRT_S')" >&2
    exit 2
fi

TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WORK="${SP_WORK:-/tmp/sp-gw}"
WEST="${WEST_PYTHON:-west}"
RENODE_TIMEOUT="${RENODE_TIMEOUT:-1200}"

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
python3 "$TOOLS/gen_resc_gw.py" --gateway "$GW_ELF" --station "$TS_ELF" --images "$WORK/images" \
    --stations "$N" --seconds "$VIRT_S" --out-dir "$WORK/run" >/dev/null

rc=0
t0=$(date +%s%N)
# Renode launch mode (SP_RENODE_MODE, see trusted/README.md):
#   hold (default):  stdin held open, colour console (fastest in the sp06 three-station table:
#                    sp06-n3-hold 659.9 s / 0.72 GiB, sp06-n3-plain 684.9 s / 0.76 GiB)
#   plain:           stdin held open + --plain (QuakeNet's default)
#   eof:             stdin at end of file; its heap grows with wall time (OOMKilled at 6 GiB after
#                    473.6 s on three stations, sp06-n3-eof)
MODE="${SP_RENODE_MODE:-hold}"
case "$MODE" in
    plain) renode_opts=(--plain); renode_hold=1 ;;
    hold)  renode_opts=(); renode_hold=1 ;;
    eof)   renode_opts=(); renode_hold=0 ;;
    *) echo "SP_RENODE_MODE must be plain, hold or eof (got '$MODE')" >&2; exit 2 ;;
esac
if [ "$renode_hold" = 1 ]; then
    timeout "$RENODE_TIMEOUT" /usr/bin/time -v -o "$WORK/run/time.txt" \
        renode --disable-xwt --console "${renode_opts[@]}" "$WORK/run/gw.resc" \
        < <(sleep 7200) >"$WORK/run/renode.out" 2>"$WORK/run/renode.err" || rc=$?
else
    timeout "$RENODE_TIMEOUT" /usr/bin/time -v -o "$WORK/run/time.txt" \
        renode --disable-xwt --console "${renode_opts[@]}" "$WORK/run/gw.resc" \
        </dev/null >"$WORK/run/renode.out" 2>"$WORK/run/renode.err" || rc=$?
fi
t1=$(date +%s%N)
wall_ms=$(( (t1 - t0) / 1000000 ))
mem=$(sed -n 's/^[[:space:]]*Maximum resident set size (kbytes): //p' "$WORK/run/time.txt" | head -1)
echo "wall_ms=$wall_ms peak_kib=${mem:-0}"
if [ "$rc" -ne 0 ]; then
    echo "renode exit $rc, last output:" >&2
    tail -n 20 "$WORK/run/renode.out" >&2
    exit 1
fi

TS_LOGS=()
for i in $(seq 0 $((N - 1))); do
    TS_LOGS+=("$WORK/run/n$i.log")
done
status=0
python3 "$TOOLS/check_transfer.py" --virt-s "$VIRT_S" "$WORK/run/n3.log" "${TS_LOGS[@]}" || status=1
if [ "$status" -ne 0 ]; then
    echo "--- $WORK/run/n3.log (first 10 and last 10 lines):" >&2
    head -n 10 "$WORK/run/n3.log" >&2 || true
    tail -n 10 "$WORK/run/n3.log" >&2 || true
    echo "--- $WORK/run/n0.log (first 10 lines):" >&2
    head -n 10 "$WORK/run/n0.log" >&2 || true
fi
exit "$status"
