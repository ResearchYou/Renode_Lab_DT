#!/usr/bin/env bash
# Build the participant gateway as uid 65534, run the trusted host suite and the VanGate
# shift in Renode, and write /workspace/output/results.json and report.html.
#
#     run_eval.sh [firmware_dir] [output_dir] [seed] [phase_us] [level] [seed_line]
#
# The trusted nodes' ELF is built at image build (/workspace/harness/node.elf) and is not
# rebuilt here. Renode and the validator run as root after every 65534 process is gone.
set -uo pipefail

FIRMWARE_DIR="${1:-/workspace/firmware}"
OUT="${2:-/workspace/output}"
SEED="${3:-1}"
PHASE="${4:-0}"
LEVEL="${5:-${VG_LEVEL:-2}}"
SEED_LINE="${6:-VG04 level=$LEVEL seed=$SEED phase_us=$PHASE replay: VG_SEED=$SEED GW_PHASE_US=$PHASE bash /workspace/scripts/entrypoint.sh}"
HARNESS=/workspace/harness
WORK=/tmp/vg
USER_DIR=/tmp/vg-user
UNTRUSTED_UID=65534
UNTRUSTED_GID=65534
WEST="${WEST_PYTHON:-west}"
BUILD_TIMEOUT_S=300
RENODE_TIMEOUT_S=280
RUN_SECONDS=30

case "$LEVEL" in
    1|2) ;;
    *) echo "VG_LEVEL must be 1 or 2: $LEVEL" >&2; exit 2 ;;
esac

mkdir -p "$OUT"
rm -f "$OUT/results.json" "$OUT/report.html" "$OUT/build.log" "$OUT/host_tests.log" \
    "$OUT/renode.err" "$OUT/uds_transcript.txt" "$OUT/seed_phase.txt"
if [ ! -f "$FIRMWARE_DIR/CMakeLists.txt" ]; then
    echo "no gateway firmware under $FIRMWARE_DIR; using /workspace/firmware_seed" >&2
    FIRMWARE_DIR=/workspace/firmware_seed
fi
FIRMWARE_DIR="$(cd "$FIRMWARE_DIR" && pwd)"

as_user() {
    (cd "$USER_DIR/run" && exec env -i \
        HOME="$USER_DIR/home" \
        PATH="/opt/zephyr-venv/bin:/usr/local/bin:/usr/bin:/bin" \
        ZEPHYR_BASE="${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}" \
        ZEPHYR_TOOLCHAIN_VARIANT="${ZEPHYR_TOOLCHAIN_VARIANT:-zephyr}" \
        ZEPHYR_SDK_INSTALL_DIR="${ZEPHYR_SDK_INSTALL_DIR:-/opt/zephyr-sdk}" \
        setpriv --reuid="$UNTRUSTED_UID" --regid="$UNTRUSTED_GID" --clear-groups \
        /bin/bash -c "$1")
}

kill_user_procs() {
    local sig pid tries
    for sig in TERM KILL; do
        tries=0
        pkill -"$sig" -u "$UNTRUSTED_UID" 2>/dev/null || true
        while pgrep -u "$UNTRUSTED_UID" >/dev/null 2>&1; do
            if [ "$tries" -ge 50 ]; then
                echo "processes of uid $UNTRUSTED_UID still running after SIG$sig" >&2
                ps -o pid,uid,stat,cmd -u "$UNTRUSTED_UID" >&2 || true
                return 1
            fi
            for pid in $(pgrep -u "$UNTRUSTED_UID" 2>/dev/null || true); do
                kill -"$sig" "$pid" 2>/dev/null || true
            done
            tries=$((tries + 1))
            sleep 0.1
        done
    done
    return 0
}

validate() {
    local host_ok="$1" host_detail="${2:-}" host_log="${3:-}"
    local renode_exit="${4:-0}" rwall="${5:-}" rss="${6:-}"
    local args=(
        --out-dir "$OUT" --logs "$OUT/logs" --level "$LEVEL"
        --seed "$SEED" --phase-us "$PHASE" --seed-line "$SEED_LINE"
        --host-tests-ok "$host_ok" --host-tests-detail "$host_detail"
        --renode-exit "$renode_exit"
    )
    [ -n "$host_log" ] && [ -f "$host_log" ] && args+=(--host-tests-log "$host_log")
    [ -n "$rwall" ] && args+=(--renode-wall "$rwall")
    [ -n "$rss" ] && args+=(--peak-rss-mb "$rss")
    python3 "$HARNESS/harness/lab_results.py" "${args[@]}"
}

fail_build() {
    local reason="$1"
    echo "FAIL build                   $reason"
    cp "$OUT/build.log" "$WORK/dump/build.log" 2>/dev/null || true
    python3 "$HARNESS/harness/lab_results.py" --out-dir "$OUT" --logs "$WORK/dump" \
        --level "$LEVEL" --seed "$SEED" --phase-us "$PHASE" --seed-line "$SEED_LINE" \
        --build-failed "$reason" --build-log "$OUT/build.log" >/dev/null 2>&1
    exit 1
}

# VG_REUSE_BUILD=1 keeps $USER_DIR/app/build between rows of a batch run of the same level
# (the source tree is replaced each row, so changed files are rebuilt incrementally).  A
# normal single run always removes $USER_DIR and does a pristine build.
REUSE_BUILD="${VG_REUSE_BUILD:-0}"
if [ "$REUSE_BUILD" = "1" ] && [ -f "$USER_DIR/app/build/build.ninja" ]; then
    rm -rf "$WORK"
    mkdir -p "$WORK/dump" "$USER_DIR/home/zcache" "$USER_DIR/run" "$USER_DIR/native"
    rm -rf "$USER_DIR/run"/*
    # Sync only files whose content changed so ninja keeps the unchanged objects.
    python3 - "$FIRMWARE_DIR" "$USER_DIR/app" <<'PYSYNC'
import os, shutil, sys
from pathlib import Path
src, dst = Path(sys.argv[1]), Path(sys.argv[2])
wanted = set()
for root, dirs, files in os.walk(src):
    rel = Path(root).relative_to(src)
    if rel == Path("."):
        dirs[:] = [d for d in dirs if d != "build"]
    for name in files:
        relf = rel / name
        wanted.add(relf)
        s, d = src / relf, dst / relf
        if not d.is_file() or d.read_bytes() != s.read_bytes():
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(s, d)
for root, dirs, files in os.walk(dst):
    rel = Path(root).relative_to(dst)
    if rel == Path("."):
        dirs[:] = [d for d in dirs if d != "build"]
    for name in files:
        relf = rel / name
        if relf not in wanted:
            (dst / relf).unlink()
PYSYNC
else
    rm -rf "$WORK" "$USER_DIR"
    rm -rf "$USER_DIR/app" "$USER_DIR/run" "$USER_DIR/native"
    mkdir -p "$WORK/dump" "$USER_DIR/home/zcache" "$USER_DIR/app" "$USER_DIR/run" "$USER_DIR/native"
    REUSE_BUILD=0
    cp -r "$FIRMWARE_DIR/." "$USER_DIR/app/"
fi
# The generated seed/key constant header is trusted and always replaces any copy in the tree.
cp "$HARNESS/include/gw_seedkey_const.h" "$USER_DIR/app/include/gw_seedkey_const.h"
cp "$HARNESS/native/test_vangate.c" "$USER_DIR/native/test_vangate.c"
chown root:root "$USER_DIR/native" "$USER_DIR/native/test_vangate.c"
chmod 0755 "$USER_DIR/native"
chmod 0644 "$USER_DIR/native/test_vangate.c"
chown -R "$UNTRUSTED_UID:$UNTRUSTED_GID" "$USER_DIR/app" "$USER_DIR/home" "$USER_DIR/run"

# 1. Participant firmware build as uid 65534 in its own copy.
cd "$USER_DIR/run"
pristine=(-p always)
[ "$REUSE_BUILD" = "1" ] && pristine=()
env -i \
    HOME="$USER_DIR/home" \
    PATH="/opt/zephyr-venv/bin:/usr/local/bin:/usr/bin:/bin" \
    ZEPHYR_BASE="${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}" \
    ZEPHYR_TOOLCHAIN_VARIANT="${ZEPHYR_TOOLCHAIN_VARIANT:-zephyr}" \
    ZEPHYR_SDK_INSTALL_DIR="${ZEPHYR_SDK_INSTALL_DIR:-/opt/zephyr-sdk}" \
    setpriv --reuid="$UNTRUSTED_UID" --regid="$UNTRUSTED_GID" --clear-groups \
    "$WEST" build "${pristine[@]}" -b stm32f4_disco -d "$USER_DIR/app/build" "$USER_DIR/app" -- \
    -DUSER_CACHE_DIR="$USER_DIR/home/zcache" -DGW_PHASE_US="$PHASE" -DVG_LEVEL="$LEVEL" \
    >"$OUT/build.log" 2>&1 &
build_pid=$!
( sleep "$BUILD_TIMEOUT_S"; kill -TERM "$build_pid" 2>/dev/null; kill_user_procs >/dev/null 2>&1 ) &
timer_pid=$!
wait "$build_pid"
build_rc=$?
cd /
kill "$timer_pid" 2>/dev/null || true
wait "$timer_pid" 2>/dev/null || true
kill_user_procs || true

if [ "$build_rc" -ne 0 ]; then
    first="$(grep -m 1 -E "error:|undefined reference|fatal error" "$OUT/build.log" || true)"
    if [ -z "$first" ]; then
        first="firmware build failed (exit $build_rc, see build.log)"
    fi
    tail -n 20 "$OUT/build.log" >&2
    fail_build "$first"
fi
gw_elf="$USER_DIR/app/build/zephyr/zephyr.elf"
if [ ! -f "$gw_elf" ] || [ -L "$gw_elf" ] || \
   [ "$(head -c 4 "$gw_elf" | od -An -tx1 | tr -d ' \n')" != "7f454c46" ]; then
    fail_build "firmware build produced no regular ELF"
fi
cp "$gw_elf" "$WORK/gw.elf"

# 2. Trusted host suite compiled against the participant sources as uid 65534.
native_srcs="gw_e2e.c gw_cluster.c gw_doors.c vg_codec.c"
if [ "$LEVEL" = "2" ]; then
    native_srcs="$native_srcs gw_isotp.c gw_uds.c"
fi
native_cmd="cd '$USER_DIR/run' && gcc -std=c11 -O2 -I'$USER_DIR/app/include' -DVG_LEVEL=$LEVEL '$USER_DIR/native/test_vangate.c'"
for s in $native_srcs; do
    native_cmd="$native_cmd '$USER_DIR/app/src/$s'"
done
native_cmd="$native_cmd -o '$USER_DIR/run/test_vangate' && '$USER_DIR/run/test_vangate'"
as_user "$native_cmd" >"$WORK/host_tests.log" 2>&1
native_rc=$?
kill_user_procs || true
host_ok="no"
host_detail="trusted host suite failed at level $LEVEL"
if [ "$native_rc" -eq 0 ] && grep -q "SUMMARY pass=" "$WORK/host_tests.log"; then
    host_ok="yes"
    host_detail="trusted host suite passed: $(grep -m 1 'SUMMARY pass=' "$WORK/host_tests.log")"
else
    first="$(grep -m 1 -E '^FAIL |error:|undefined reference' "$WORK/host_tests.log" || true)"
    if [ -n "$first" ]; then
        host_detail="trusted host suite failed: $first"
    else
        host_detail="trusted host suite failed: $(grep -m 1 'SUMMARY pass=' "$WORK/host_tests.log" || echo "exit $native_rc")"
    fi
fi
cp "$WORK/host_tests.log" "$OUT/host_tests.log" 2>/dev/null || true

# 3. Trusted phase: generate the .resc against the prebuilt trusted node ELF and run Renode.
VG_NODE_ELF="$HARNESS/node.elf" VG_LEVEL="$LEVEL" \
    python3 "$HARNESS/tools/gen_resc.py" "$SEED" "$RUN_SECONDS" "$WORK/gw.elf" \
    "$WORK/dump" >"$WORK/gen_resc.out" 2>&1 || {
        echo "gen_resc failed: $(cat "$WORK/gen_resc.out")" >&2
        fail_build "trusted script generation failed"
    }
set +e
/usr/bin/time -v -o "$WORK/renode.time" timeout "$RENODE_TIMEOUT_S" \
    renode --disable-xwt --console --plain "$WORK/dump/vangate.resc" \
    >"$WORK/renode.log" 2>"$OUT/renode.err"
renode_rc=$?
set -e
cp "$WORK/renode.log" "$OUT/renode.log" 2>/dev/null || true
mkdir -p "$OUT/logs"
cp "$WORK/dump"/n*.log "$OUT/logs/" 2>/dev/null || true
cp "$WORK/dump/meta.json" "$OUT/logs/" 2>/dev/null || true
rwall="$(sed -n 's/.*Elapsed (wall clock) time.*: *//p' "$WORK/renode.time" 2>/dev/null | tail -1)"
rss_kb="$(sed -n 's/.*Maximum resident set size (kbytes): *//p' "$WORK/renode.time" 2>/dev/null | tail -1)"
if [ -n "$rwall" ]; then
    rwall="$(python3 - "$rwall" <<'PY'
import sys
p = sys.argv[1].split(':')
print(int(p[0])*60 + float(p[1]) if len(p) == 2 else (int(p[0])*3600 + int(p[1])*60 + float(p[2]) if len(p) == 3 else float(p[0])))
PY
)"
fi
rss_mb=""
[ -n "$rss_kb" ] && rss_mb="$(python3 -c "print(${rss_kb}/1024.0)")"

validate "$host_ok" "$host_detail" "$WORK/host_tests.log" "$renode_rc" "$rwall" "$rss_mb"
exit $?
