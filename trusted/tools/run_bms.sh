#!/usr/bin/env bash
# Build the trusted nodes and a participant BMU firmware tree, run the 41 s scenario under
# Renode and keep the logs.
#
#     trusted/tools/run_bms.sh <bmu_dir> <work> [seconds]
#
# The CMUs and PDU are built first, as root, before any participant code runs. Everything that
# reads or builds participant files then does so as uid/gid 65534 in a directory of its own
# (/tmp/vc-user): the BMU is built there, then every process of uid 65534 is killed and waited
# for before the ELF is copied out. The trusted side generates the .resc and runs Renode as
# root in the work directory. Each build has its own Zephyr cache (USER_CACHE_DIR). The work
# directory is wiped first, so the firmware tree may be mounted read-only.
set -euo pipefail

if [ "$#" -ne 2 ] && [ "$#" -ne 3 ]; then
    echo "usage: run_bms.sh <bmu_dir> <work> [seconds]" >&2
    exit 2
fi
BMU_DIR="$(cd "$1" && pwd)"
WORK="$2"
SECONDS_RUN="${3:-${VC_SECONDS:-41}}"
PHASE_US="${BMS_PHASE_US:-0}"
case "$PHASE_US" in
    ''|*[!0-9]*) echo "BMS_PHASE_US must be 0..99999: $PHASE_US" >&2; exit 2 ;;
esac
if [ "$PHASE_US" -gt 99999 ]; then
    echo "BMS_PHASE_US must be 0..99999: $PHASE_US" >&2
    exit 2
fi
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WEST="${WEST_PYTHON:-west}"
USER_DIR=/tmp/vc-user
UNTRUSTED_UID=65534
UNTRUSTED_GID=65534
export ZEPHYR_BASE="${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}"
export ZEPHYR_TOOLCHAIN_VARIANT="${ZEPHYR_TOOLCHAIN_VARIANT:-zephyr}"
export ZEPHYR_SDK_INSTALL_DIR="${ZEPHYR_SDK_INSTALL_DIR:-/opt/zephyr-sdk}"

# Run one shell command as nobody, in its own home, with nothing from root's environment.
as_user() {
    (cd "$USER_DIR/run" && exec env -i \
        HOME="$USER_DIR/home" \
        PATH="/opt/zephyr-venv/bin:/usr/local/bin:/usr/bin:/bin" \
        ZEPHYR_BASE="${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}" \
        ZEPHYR_TOOLCHAIN_VARIANT="${ZEPHYR_TOOLCHAIN_VARIANT:-zephyr}" \
        ZEPHYR_SDK_INSTALL_DIR="${ZEPHYR_SDK_INSTALL_DIR:-/opt/zephyr-sdk}" \
        python3 -c 'import os, sys
os.setgroups([])
os.setgid(int(sys.argv[1]))
os.setuid(int(sys.argv[1]))
os.execv("/bin/bash", ["/bin/bash", "-c", sys.argv[2]])' "$UNTRUSTED_UID" "$1")
}

# PIDs of every process running as the unprivileged uid, from /proc (no procps needed).
user_pids() {
    python3 -c 'import os, sys
uid = int(sys.argv[1])
for name in os.listdir("/proc"):
    if not name.isdigit():
        continue
    try:
        with open(f"/proc/{name}/status", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("Uid:"):
                    if int(line.split()[1]) == uid:
                        print(name)
                    break
    except OSError:
        pass' "$UNTRUSTED_UID"
}

# Kill every process of the unprivileged uid and wait until none is left. Returns non-zero if
# a process of that uid survives.
kill_user_procs() {
    local sig pid tries pids
    for sig in TERM KILL; do
        tries=0
        pids="$(user_pids)"
        for pid in $pids; do
            kill -"$sig" "$pid" 2>/dev/null || true
        done
        while :; do
            pids="$(user_pids)"
            [ -z "$pids" ] && break
            if [ "$tries" -ge 50 ]; then
                echo "processes of uid $UNTRUSTED_UID still running after SIG$sig:" >&2
                ps -o pid,uid,stat,cmd -u "$UNTRUSTED_UID" >&2 || true
                return 1
            fi
            for pid in $pids; do
                kill -"$sig" "$pid" 2>/dev/null || true
            done
            tries=$((tries + 1))
            sleep 0.1
        done
    done
    return 0
}

# --- Trusted build first: the CMUs and PDU are built as root before participant code runs. ---
rm -rf "$WORK" "$USER_DIR"
mkdir -p "$WORK/dump"
chmod 0700 "$WORK" # copies of the trusted sources and ELFs: not for the participant's build
for app in cmu pdu; do
    cp -r "$TRUSTED/$app" "$WORK/$app"
done
cp -r "$TRUSTED/common" "$WORK/common"

build_trusted() {
    local app="$1"
    if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/$app/build" "$WORK/$app" \
        -- -DUSER_CACHE_DIR="$WORK/zcache-$app" >"$WORK/$app.build.log" 2>&1; then
        echo "build of trusted $app failed:" >&2
        if ! grep -E "error:|undefined reference" "$WORK/$app.build.log" >&2; then
            tail -n 20 "$WORK/$app.build.log" >&2
        fi
        exit 2
    fi
}
build_trusted cmu
build_trusted pdu

# --- Untrusted phase: the participant BMU build runs as uid 65534. ---
mkdir -p "$USER_DIR/home/zcache" "$USER_DIR/app" "$USER_DIR/run"
cp -r "$BMU_DIR/." "$USER_DIR/app/"
rm -rf "$USER_DIR/app/build"
chown -R "$UNTRUSTED_UID:$UNTRUSTED_GID" "$USER_DIR"

if ! as_user "cd '$USER_DIR/app' && '$WEST' build -p always -b stm32f4_disco -d '$USER_DIR/app/build' '$USER_DIR/app' -- -DUSER_CACHE_DIR='$USER_DIR/home/zcache'" \
        >"$USER_DIR/run/bmu.build.log" 2>&1; then
    kill_user_procs || true
    echo "build of participant BMU failed:" >&2
    if ! grep -E "error:|undefined reference" "$USER_DIR/run/bmu.build.log" >&2; then
        tail -n 20 "$USER_DIR/run/bmu.build.log" >&2
    fi
    cp "$USER_DIR/run/bmu.build.log" "$WORK/bmu.build.log" 2>/dev/null || true
    : > "$WORK/bmu.build.failed"
    exit 1
fi

# --- Trusted phase: no process of uid 65534 is left alive before anything is copied out. ---
kill_user_procs
bmu_elf="$USER_DIR/app/build/zephyr/zephyr.elf"
if [ ! -f "$bmu_elf" ]; then
    echo "BMU ELF missing after the unprivileged build: $bmu_elf" >&2
    cp "$USER_DIR/run/bmu.build.log" "$WORK/bmu.build.log" 2>/dev/null || true
    : > "$WORK/bmu.build.failed"
    exit 1
fi
cp "$bmu_elf" "$WORK/bmu.elf"

"$TOOLS/gen_resc.py" --cmu "$WORK/cmu/build/zephyr/zephyr.elf" \
    --pdu "$WORK/pdu/build/zephyr/zephyr.elf" --bmu "$WORK/bmu.elf" \
    --physics --seconds "$SECONDS_RUN" --out-dir "$WORK/dump" --phase-us "$PHASE_US"

set +e
timeout 900 /usr/bin/time -v renode --disable-xwt --console --plain \
    --pid-file "$WORK/renode.pid" "$WORK/dump/voltchain.resc" \
    >"$WORK/renode.out" 2>"$WORK/renode.err"
renode_status=$?
set -e
wc -c <"$WORK/renode.out" | sed 's/^/renode output bytes: /'
grep -E "Elapsed \(wall clock\)|Maximum resident" "$WORK/renode.err" | sed 's/^[[:space:]]*//' || true
echo "$renode_status" > "$WORK/renode.exit"
if [ "$renode_status" -ne 0 ]; then
    echo "renode exited with $renode_status, last output:" >&2
    tail -n 20 "$WORK/renode.err" >&2
    exit 1
fi
cp "$WORK/dump/n0.log" "$WORK/output-bmu.log" 2>/dev/null || true
echo "logs in $WORK/dump"
