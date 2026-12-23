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

say() { printf '[%s] %s\n' "$(date +%H:%M:%S.%3N)" "$*" >&2; }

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

say "== generate seed $SEED"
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

say "== build trusted nodes and station"
if [ -n "${QN_N7_ELF:-}" ] && [ -f "$QN_N7_ELF" ]; then
    N7_ELF="$QN_N7_ELF"
    say "== trusted n7 prebuilt: $N7_ELF"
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
    say "== build station (cache)"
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
    say "== build station"
    build station
fi
say "== station build done"
say "== gen_resc"

python3 "$TOOLS/gen_resc.py" --n7 "$N7_ELF" \
    --no-teststation --station-elf "$WORK/apps/station/build/zephyr/zephyr.elf" \
    --stations 1,2,3,4,5,6 --resd-dir "$WORK/run" --truth "$WORK/run/truth.json" \
    --f5 --f4 --seconds "$SECONDS_VIRT" --out-dir "$WORK/run" >&2

say "== renode start ($SECONDS_VIRT virtual s, S1..S6 + n7, F4+F5)"
rc=0
# Renode --console launch modes, measured on qn05 with the reference station (same six
# check lines in every mode; runs rmode-*):
#   stdin held open + --plain:              213 s wall, 0.83 GB peak (274 s pod CPU; default,
#                                           rmode-hold-plain; 239 s in rmode-rv-holdplain)
#   stdin held open + --plain + --hide-log: 215 s wall, 0.84 GB peak (297 s pod CPU;
#                                           rmode-hold-plain-hidelog; 213 s in rmode-rv-default)
#   stdin held open:                        453 s wall, 0.83 GB peak (532 s pod CPU; qn05-rv-ref)
#   stdin at end of file:                   176 s wall, 3.03 GB peak (441 s pod CPU;
#                                           qn05-rv-ref-nostdin, memory grows about 17 MB/s)
# Peak GB is peak_kib / 1e6, as in qn05.md. The default keeps stdin open so the console
# does not accumulate its log, and passes --plain: without the colour escapes the held-open
# console costs half the time. --hide-log gains nothing measurable on top (the two differ by
# less than the spread between nodes) and removes Renode's own log from console.log, which is
# what a failed start is diagnosed from, so it is not in the default. Other probes, same six lines: --plain alone 190 s / 3.09 GB (rmode-plain),
# --hide-log 209 s / 3.32 GB (rmode-hidelog), hold + --hide-log 235 s / 0.81 GB
# (rmode-hold-hidelog), --port 12345 without --console 288 s / 0.82 GB (rmode-port),
# script -qfc pty 233 s / 0.82 GB (rmode-pty), hold + plain + hide-log + hide-analyzers
# 273 s / 0.83 GB on a loaded worker (rmode-hold-all). Give the run 4 GiB anyway.
# QN_RENODE_MODE=hold-plain-hidelog|hold|closed (or QN_RENODE_STDIN=hold|closed) selects
# another mode; the default is hold-plain.
MODE="${QN_RENODE_MODE:-}"
if [ -z "$MODE" ]; then
    case "${QN_RENODE_STDIN:-}" in
        hold) MODE=hold ;;
        closed) MODE=closed ;;
        hold-plain) MODE=hold-plain ;;
        *) MODE=hold-plain ;;
    esac
fi
case "$MODE" in
    hold-plain-hidelog) renode_opts=(--plain --hide-log); renode_hold=1 ;;
    hold-plain)         renode_opts=(--plain); renode_hold=1 ;;
    hold)               renode_opts=(); renode_hold=1 ;;
    closed)             renode_opts=(); renode_hold=0 ;;
    *) echo "unknown QN_RENODE_MODE=$MODE (want hold-plain-hidelog, hold-plain, hold, closed)" >&2; exit 2 ;;
esac
renode_cmd=(timeout "$RENODE_TIMEOUT" /usr/bin/time -v -o "$WORK/run/time.txt"
    renode --disable-xwt --console "${renode_opts[@]}" "$WORK/run/quakenet.resc")
if [ "$renode_hold" = 1 ]; then
    "${renode_cmd[@]}" < <(sleep 7200) >"$WORK/run/console.log" 2>&1 || rc=$?
else
    "${renode_cmd[@]}" </dev/null >"$WORK/run/console.log" 2>&1 || rc=$?
fi
sed -i 's/\x1b\[[0-9;]*m//g' "$WORK/run/console.log"
wall_s=$(awk -F': ' '/^[[:space:]]*Elapsed \(wall clock\)/{split($2,a,":"); n=length(a); print a[n-2]*3600+a[n-1]*60+a[n]}' "$WORK/run/time.txt" 2>/dev/null || echo 0)
mem_kib=$(sed -n 's/^[[:space:]]*Maximum resident set size (kbytes): //p' "$WORK/run/time.txt" | head -1)
say "renode exit=$rc wall_s=$wall_s peak_kib=${mem_kib:-0}"
if [ ! -s "$WORK/run/n7.log" ]; then
    echo "no n7.log; console tail:" >&2
    tail -20 "$WORK/run/console.log" >&2
    exit 1
fi
if [ "$rc" -ne 0 ] && [ "$rc" -ne 124 ]; then
    echo "renode failed (exit $rc)" >&2
fi

say "== validate start"
status=0
python3 "$TOOLS/check_core.py" "$WORK/run/n7.log" "$WORK/run/truth.json" \
    --samples-dir "$WORK/run" || status=$?
say "== validate done status=$status"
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