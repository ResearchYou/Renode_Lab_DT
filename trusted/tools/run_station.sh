#!/usr/bin/env bash
# QuakeNet qn-03a network run: n7 with the reference station on S1..S6 for 45 virtual s
# (F4 and F5 on, S5 flat-lined by its RESD), then check_core.py.
#
#     bash trusted/tools/run_station.sh [SEED]      # exit 0 only if all six check lines PASS
#
# Defaults: SEED=1, STATION_DIR=reference/station (from the repo root, QN_ROOT or the cwd).
# Prints the six check lines; run id and timings are on stderr.
set -euo pipefail

SEED="${1:-1}"
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
ROOT="${QN_ROOT:-$(cd "$TRUSTED/.." && pwd)}"
STATION="${STATION_DIR:-$ROOT/reference/station}"
WORK="${QN_WORK:-/tmp/qn03a-net}"
WEST="${WEST_PYTHON:-west}"
SECONDS_VIRT=45
RENODE_TIMEOUT="${RENODE_TIMEOUT:-1500}"

if [ ! -d "$STATION" ]; then
    echo "no reference station at $STATION (set STATION_DIR)" >&2
    exit 2
fi

rm -rf "$WORK"
mkdir -p "$WORK/apps" "$WORK/run"
cp -r "$TRUSTED/common" "$WORK/apps/common"
cp -r "$TRUSTED/n7" "$WORK/apps/n7"
cp -r "$TRUSTED/renode" "$WORK/apps/renode"
cp -r "$STATION" "$WORK/apps/station"

echo "== generate seed $SEED" >&2
python3 "$TRUSTED/gen/quake_gen.py" --seed "$SEED" --out "$WORK/run" --seconds "$SECONDS_VIRT" >&2

build() {
    local app="$1"
    if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/apps/$app/build" "$WORK/apps/$app" \
        >"$WORK/$app.build.log" 2>&1; then
        echo "build of $app failed:" >&2
        grep -E "error:|undefined reference" "$WORK/$app.build.log" >&2 || tail -n 20 "$WORK/$app.build.log" >&2
        exit 1
    fi
}

echo "== build n7 and station" >&2
if [ -n "${QN_N7_ELF:-}" ] && [ -f "$QN_N7_ELF" ]; then
    N7_ELF="$QN_N7_ELF"
else
    build n7
    N7_ELF="$WORK/apps/n7/build/zephyr/zephyr.elf"
fi
if [ -d "${QN_STATION_CACHE:-}" ]; then
    # Reuse the Zephyr kernel/library objects built into the image for the participant's
    # station project; the app sources (and their objects) are rebuilt from $STATION.
    rm -rf "$WORK/apps/station/build"
    cp -a "$QN_STATION_CACHE" "$WORK/apps/station/build"
    rm -rf "$WORK/apps/station/build/CMakeFiles/app.dir" \
        "$WORK/apps/station/build/zephyr/zephyr.elf"
    if ! "$WEST" build -p auto -b stm32f4_disco -d "$WORK/apps/station/build" \
            "$WORK/apps/station" >"$WORK/station.build.log" 2>&1; then
        if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/apps/station/build" \
                "$WORK/apps/station" >"$WORK/station.build.log" 2>&1; then
            echo "build of station failed:" >&2
            grep -E "error:|undefined reference" "$WORK/station.build.log" >&2 \
                || tail -n 20 "$WORK/station.build.log" >&2
            exit 1
        fi
    fi
else
    build station
fi

python3 "$TOOLS/gen_resc.py" --n7 "$N7_ELF" \
    --no-teststation --station-elf "$WORK/apps/station/build/zephyr/zephyr.elf" \
    --stations 1,2,3,4,5,6 --resd-dir "$WORK/run" --truth "$WORK/run/truth.json" \
    --f5 --f4 --seconds "$SECONDS_VIRT" --out-dir "$WORK/run" >&2

echo "== renode ($SECONDS_VIRT virtual s, S1..S6 + n7, F4+F5)" >&2
rc=0
# Renode's --console has two modes here, measured on the same image and node with the
# reference station (same six check lines in both):
#   stdin at end of file: 176 s wall, 3.03 GB peak (grows about 17 MB per wall second);
#   stdin held open:      453 s wall, 0.83 GB peak.
# The default is the fast one; give the run 4 GiB or more. QN_RENODE_STDIN=hold picks the
# small, slow one (runs qn05-rv-ref-nostdin and qn05-rv-ref).
renode_cmd=(timeout "$RENODE_TIMEOUT" /usr/bin/time -v -o "$WORK/run/time.txt"
    renode --disable-xwt --console "$WORK/run/quakenet.resc")
if [ "${QN_RENODE_STDIN:-closed}" = hold ]; then
    "${renode_cmd[@]}" < <(sleep 7200) >"$WORK/run/console.log" 2>&1 || rc=$?
else
    "${renode_cmd[@]}" </dev/null >"$WORK/run/console.log" 2>&1 || rc=$?
fi
sed -i 's/\x1b\[[0-9;]*m//g' "$WORK/run/console.log"
wall_s=$(awk -F': ' '/^[[:space:]]*Elapsed \(wall clock\)/{split($2,a,":"); n=length(a); print a[n-2]*3600+a[n-1]*60+a[n]}' "$WORK/run/time.txt" 2>/dev/null || echo 0)
mem_kib=$(sed -n 's/^[[:space:]]*Maximum resident set size (kbytes): //p' "$WORK/run/time.txt" | head -1)
echo "renode exit=$rc wall_s=$wall_s peak_kib=${mem_kib:-0}" >&2
if [ ! -s "$WORK/run/n7.log" ]; then
    echo "no n7.log; console tail:" >&2
    tail -20 "$WORK/run/console.log" >&2
    exit 1
fi
if [ "$rc" -ne 0 ] && [ "$rc" -ne 124 ]; then
    echo "renode failed (exit $rc)" >&2
fi

status=0
python3 "$TOOLS/check_core.py" "$WORK/run/n7.log" "$WORK/run/truth.json" || status=$?
if [ "$status" -ne 0 ]; then
    echo "--- n7.log lines: $(wc -l < "$WORK/run/n7.log")" >&2
    # Station UART text is the participant's: quote it with a prefix so no line of it can be
    # read as a check line by lab_results.py.
    { grep -E "PICK|fault F4|HEARTBEAT" "$WORK/run/n7.log" || true; } | head -20 \
        | sed 's/^/    | /' >&2
    for k in 1 2 3 4 5 6; do
        echo "--- n$k.log:" >&2
        { tail -5 "$WORK/run/n$k.log" 2>/dev/null || true; } | sed 's/^/    | /' >&2
    done
fi
exit "$status"