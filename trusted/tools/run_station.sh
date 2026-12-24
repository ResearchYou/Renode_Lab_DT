#!/usr/bin/env bash
# One graded run: n7 with a station firmware on S1..S6 for 45 virtual s, then check_core.py.
#
#     bash trusted/tools/run_station.sh [SEED]
#
# Exit status: 0 every check passed, 1 a check failed, 3 void (the platform could not judge the
# run), 4 the station did not build. Left in $QN_WORK: native.json (host suite), checks.json
# (verdicts), station.build.log, native.log, void.txt (why, on exit 3), run/ (logs, truth.json).
#
# Order matters. Participant files are read, compiled and executed first, as uid 65534 in a
# directory of their own, while nothing about the event exists. Then every process of that uid
# is killed, the ELF is copied out, and only then is the seed drawn (SEED, else /dev/urandom) and
# the event generated.
#
# Defaults: STATION_DIR=reference/station from the repo root (QN_ROOT).
set -euo pipefail

SEED="${1:-}"
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
ROOT="${QN_ROOT:-$(cd "$TRUSTED/.." && pwd)}"
STATION="${STATION_DIR:-$ROOT/reference/station}"
SUITE="${QN_SUITE_DIR:-$ROOT/firmware/tests}"
WORK="${QN_WORK:-/tmp/qn03a-net}"
WEST="${WEST_PYTHON:-west}"
SECONDS_VIRT=45
RENODE_TIMEOUT="${RENODE_TIMEOUT:-1500}"
UNTRUSTED_UID=65534
UNTRUSTED_GID=65534
MAX_ELF_SIZE=$((16 * 1024 * 1024))

say() { printf '[%s] %s\n' "$(date +%H:%M:%S.%3N)" "$*" >&2; }

# Participant text goes to stderr with a prefix, so it cannot be read as the harness's.
quote() { sed 's/^/    | /' >&2; }

void() {
    say "VOID: $*"
    mkdir -p "$WORK"
    printf '%s\n' "$*" >"$WORK/void.txt"
    exit 3
}
# Any command of the trusted side that fails unexpectedly is the platform's failure.
trap 'void "the harness failed at line $LINENO of run_station.sh"' ERR

case "$SEED" in
    *[!0-9]*) echo "SEED must be a non-negative integer: $SEED" >&2; exit 2 ;;
esac
[ -d "$STATION" ] || { echo "no station firmware at $STATION (set STATION_DIR)" >&2; exit 2; }

rm -rf "$WORK"
mkdir -p "$WORK/apps" "$WORK/user/home" "$WORK/user/native"
mkdir -m 0700 "$WORK/run"
[ "$(id -u)" = 0 ] || void "the harness must start as root to build the station as uid $UNTRUSTED_UID"

# --- trusted build, before any participant file is read
if [ -n "${QN_N7_ELF:-}" ] && [ -f "$QN_N7_ELF" ]; then
    N7_ELF="$QN_N7_ELF"
    say "== trusted n7 prebuilt: $N7_ELF"
else
    say "== build n7"
    cp -r "$TRUSTED/common" "$WORK/apps/common"
    cp -r "$TRUSTED/n7" "$WORK/apps/n7"
    "$WEST" build -p always -b stm32f4_disco -d "$WORK/apps/n7/build" "$WORK/apps/n7" -- \
        -DUSER_CACHE_DIR="$WORK/apps/zcache" >"$WORK/n7.build.log" 2>&1 \
        || void "the trusted node n7 did not build"
    N7_ELF="$WORK/apps/n7/build/zephyr/zephyr.elf"
fi

# --- participant phase
# Run one shell command as nobody, in its own home, with nothing from root's environment.
as_user() {
    (cd "$WORK/user" && exec env -i \
        HOME="$WORK/user/home" \
        PATH="/opt/zephyr-venv/bin:/usr/local/bin:/usr/bin:/bin" \
        ZEPHYR_BASE="${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}" \
        ZEPHYR_TOOLCHAIN_VARIANT="${ZEPHYR_TOOLCHAIN_VARIANT:-zephyr}" \
        ZEPHYR_SDK_INSTALL_DIR="${ZEPHYR_SDK_INSTALL_DIR:-/opt/zephyr-sdk}" \
        setpriv --reuid="$UNTRUSTED_UID" --regid="$UNTRUSTED_GID" --clear-groups \
        /bin/bash -c "$1")
}

# Kill every process of the unprivileged uid and wait until none is left.
kill_user_procs() {
    local tries=0
    while pgrep -u "$UNTRUSTED_UID" >/dev/null 2>&1; do
        [ "$tries" -lt 50 ] || return 1
        pkill -KILL -u "$UNTRUSTED_UID" 2>/dev/null || true
        tries=$((tries + 1))
        sleep 0.1
    done
}

cp -r "$STATION" "$WORK/apps/station"
rm -rf "$WORK/apps/station/build"
if [ -d "${QN_STATION_CACHE:-}" ]; then
    # Reuse the Zephyr kernel and library objects built into the image for the starter; the
    # app's objects are rebuilt from $STATION.
    cp -a "$QN_STATION_CACHE" "$WORK/apps/station/build"
    rm -rf "$WORK/apps/station/build/CMakeFiles/app.dir" "$WORK/apps/station/build/zephyr/zephyr.elf"
fi
# The suite is the harness's copy, not the participant's.
cp -r "$SUITE" "$WORK/user/native/tests"
rm -f "$WORK/user/native/tests/test_quakenet"
cp -r "$STATION/src" "$STATION/include" "$WORK/user/native/" 2>/dev/null || true
chown -R "$UNTRUSTED_UID:$UNTRUSTED_GID" "$WORK/apps/station" "$WORK/user"

say "== host suite"
native=0
as_user "timeout 60 make -C '$WORK/user/native/tests'" >"$WORK/native.log" 2>&1 || native=$?
count="$(grep -aoE '^[0-9]+ checks, [0-9]+ failed$' "$WORK/native.log" | tail -1 || true)"
python3 - "$WORK/native.json" "$native" "$count" <<'PY'
import json, sys
path, status, count = sys.argv[1:]
ok = status == "0" and count.endswith(" checks, 0 failed")
detail = count or "the suite did not compile or did not finish"
json.dump({"passed": ok, "detail": detail}, open(path, "w", encoding="utf-8"))
PY
[ "$native" -eq 0 ] || { grep -aE "^FAIL|error:" "$WORK/native.log" || true; } | head -20 | quote || true

say "== build station"
APP="$WORK/apps/station"
rm -f "$WORK/station.build.log"
station_build() {
    as_user "'$WEST' build -p $1 -b stm32f4_disco -d '$APP/build' '$APP' -- \
        -DUSER_CACHE_DIR='$WORK/user/zcache'" >"$WORK/station.build.log" 2>&1
}
built=1
if [ -d "${QN_STATION_CACHE:-}" ] && station_build auto; then built=0
elif station_build always; then built=0; fi
kill_user_procs || void "processes of the station build could not be stopped"
SRC_ELF="$APP/build/zephyr/zephyr.elf"
if [ "$built" -ne 0 ] || [ -L "$SRC_ELF" ] || [ ! -f "$SRC_ELF" ] \
    || [ "$(stat -c %s "$SRC_ELF")" -gt "$MAX_ELF_SIZE" ] \
    || [ "$(head -c 4 "$SRC_ELF" | od -An -tx1 | tr -d ' \n')" != 7f454c46 ]; then
    say "build of station failed:"
    { grep -aE "error:|undefined reference" "$WORK/station.build.log" \
        || tail -n 20 "$WORK/station.build.log"; } | head -40 | quote || true
    exit 4
fi
cp "$SRC_ELF" "$WORK/run/station.elf"

# --- the event, only now
[ -n "$SEED" ] || SEED=$(od -An -N4 -tu4 /dev/urandom | tr -d ' ')
say "== draw the run of seed $SEED"
python3 "$TRUSTED/gen/draw_run.py" --seed "$SEED" --out "$WORK/run" --seconds "$SECONDS_VIRT" >&2
F5_ORIGIN_MS="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["f5_origin_ms"])' \
    "$WORK/run/truth.json")"
F5_SKIPS="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["f5_skips"])' \
    "$WORK/run/truth.json")"
python3 "$TOOLS/gen_resc.py" --n7 "$N7_ELF" \
    --no-teststation --station-elf "$WORK/run/station.elf" \
    --stations 1,2,3,4,5,6 --resd-dir "$WORK/run" --truth "$WORK/run/truth.json" \
    --f4 --f5 --f6 --f5-origin-ms "$F5_ORIGIN_MS" --f5-skips "$F5_SKIPS" \
    --seconds "$SECONDS_VIRT" --out-dir "$WORK/run" >&2

say "== renode start ($SECONDS_VIRT virtual s, S1..S6 + n7, F4, F5, F6)"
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
renode_cmd=(timeout "$RENODE_TIMEOUT" "${QN_TIME:-/usr/bin/time}" -v -o "$WORK/run/time.txt"
    renode --disable-xwt --console "${renode_opts[@]}" "$WORK/run/quakenet.resc")
if [ "$renode_hold" = 1 ]; then
    "${renode_cmd[@]}" < <(sleep 7200) >"$WORK/run/console.log" 2>&1 || rc=$?
else
    "${renode_cmd[@]}" </dev/null >"$WORK/run/console.log" 2>&1 || rc=$?
fi
sed -i 's/\x1b\[[0-9;]*m//g' "$WORK/run/console.log"
wall_s=$(awk -F': ' '/^[[:space:]]*Elapsed \(wall clock\)/{split($2,a,":"); n=length(a); print a[n-2]*3600+a[n-1]*60+a[n]}' "$WORK/run/time.txt" 2>/dev/null || echo 0)
mem_kib=$(sed -n 's/^[[:space:]]*Maximum resident set size (kbytes): //p' "$WORK/run/time.txt" 2>/dev/null | head -1 || true)
say "renode exit=$rc wall_s=$wall_s peak_kib=${mem_kib:-0}"
if [ "$rc" -eq 124 ]; then
    void "Renode did not finish 45 virtual seconds in $RENODE_TIMEOUT s (a firmware that polls the clock or a register in a loop does this)"
elif [ "$rc" -ne 0 ]; then
    tail -20 "$WORK/run/console.log" | quote
    void "Renode stopped with exit status $rc"
fi

say "== validate start"
status=0
python3 "$TOOLS/check_core.py" "$WORK/run/n7.log" "$WORK/run/truth.json" \
    --samples-dir "$WORK/run" --json "$WORK/checks.json" || status=$?
say "== validate done status=$status"
case "$status" in
    0) exit 0 ;;
    1 | 3) ;;
    *) void "check_core.py stopped with exit status $status" ;;
esac
{ grep -aE "PICK|fault F[46]|HEARTBEAT|junk" "$WORK/run/n7.log" 2>/dev/null || true; } | head -20 | quote || true
for k in 1 2 3 4 5 6; do
    echo "--- n$k.log:" >&2
    { tail -5 "$WORK/run/n$k.log" 2>/dev/null || true; } | quote
done
exit "$status"
