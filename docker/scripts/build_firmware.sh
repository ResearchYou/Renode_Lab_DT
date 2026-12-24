#!/bin/bash
# Build the participant firmware as uid/gid 65534 on a copy in /tmp, then copy only the
# token ELF out as root. The participant's Makefile is therefore executed without write
# access to /workspace/output, /workspace/scripts, /workspace/renode or /workspace/build.
set -euo pipefail

SRC_DIR=/workspace/firmware
BUILD_DIR=/workspace/build
OUTPUT_DIR=/workspace/output
USER_DIR=/tmp/firmware-user
UNTRUSTED_UID=65534
UNTRUSTED_GID=65534
MAX_ELF_SIZE=$((8 * 1024 * 1024))

echo "=== Building STM32F4 mock HID token firmware ==="

# Run one command as nobody, in its own home, with nothing from root's environment.
as_user() {
    (cd "$USER_DIR/firmware" && exec env -i \
        HOME="$USER_DIR/home" \
        PATH="/usr/local/bin:/usr/bin:/bin" \
        setpriv --reuid="$UNTRUSTED_UID" --regid="$UNTRUSTED_GID" --clear-groups \
        /bin/bash -c "$1")
}

# Kill every process of the unprivileged uid and wait until none is left. pgrep -u scans
# every process, so a background process the participant left in its own session is killed
# too. Returns non-zero if a process of that uid survives.
kill_user_procs() {
    local sig pid tries
    for sig in TERM KILL; do
        tries=0
        pkill -"$sig" -u "$UNTRUSTED_UID" 2>/dev/null || true
        while pgrep -u "$UNTRUSTED_UID" >/dev/null 2>&1; do
            if [ "$tries" -ge 50 ]; then
                echo "processes of uid $UNTRUSTED_UID still running after SIG$sig:" >&2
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

rm -rf "$USER_DIR"
mkdir -p "$USER_DIR/home" "$USER_DIR/firmware"
cp -R "$SRC_DIR/." "$USER_DIR/firmware/"
chown -R "$UNTRUSTED_UID:$UNTRUSTED_GID" "$USER_DIR"

mkdir -p "$OUTPUT_DIR"
rm -f "$OUTPUT_DIR/build.log"

if ! as_user "make -C '$USER_DIR/firmware' BUILDDIR='$USER_DIR/firmware/build' -j$(nproc)" \
        >"$USER_DIR/build.log" 2>&1; then
    kill_user_procs || true
    cp "$USER_DIR/build.log" "$OUTPUT_DIR/build.log" 2>/dev/null || true
    cat "$USER_DIR/build.log"
    echo "build of $SRC_DIR failed" >&2
    exit 1
fi
cat "$USER_DIR/build.log"
cp "$USER_DIR/build.log" "$OUTPUT_DIR/build.log" 2>/dev/null || true

# --- Trusted phase: no process of uid 65534 is left alive before anything is copied out.
kill_user_procs

ELF="$USER_DIR/firmware/build/token.elf"
if [ -L "$ELF" ] || [ ! -f "$ELF" ]; then
    echo "token.elf missing or not a regular file: $ELF" | tee -a "$OUTPUT_DIR/build.log" >&2
    exit 1
fi
size=$(stat -c %s "$ELF")
if [ "$size" -le 4 ] || [ "$size" -gt "$MAX_ELF_SIZE" ]; then
    echo "token.elf has an unexpected size: $size bytes" | tee -a "$OUTPUT_DIR/build.log" >&2
    exit 1
fi
if [ "$(head -c 4 "$ELF" | od -An -tx1 | tr -d ' \n')" != "7f454c46" ]; then
    echo "token.elf is not an ELF file" | tee -a "$OUTPUT_DIR/build.log" >&2
    exit 1
fi

if ! python3 /workspace/harness/elf_guard.py "$ELF" >"$USER_DIR/guard.log" 2>&1; then
    tee -a "$OUTPUT_DIR/build.log" <"$USER_DIR/guard.log" >&2
    exit 1
fi

mkdir -p "$BUILD_DIR"
rm -f "$BUILD_DIR/token.elf"
cp "$ELF" "$BUILD_DIR/token.elf"
chown root:root "$BUILD_DIR/token.elf"
chmod 0644 "$BUILD_DIR/token.elf"
rm -rf "$USER_DIR"

echo "=== Build complete ==="
ls -la "$BUILD_DIR/token.elf"