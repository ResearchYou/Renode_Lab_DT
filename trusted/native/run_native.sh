#!/usr/bin/env bash
# Trusted PressGuard native suite: compile the two trusted test files against the
# participant's eight module sources (overwriting the nine interface headers with the trusted
# copies) and run the binary with a random nonce as its only argument.
#
#     run_native.sh PARTICIPANT_DIR WORK_DIR
#
# Writes WORK_DIR/native_suite.log: first line "NATIVE_SUITE passed=N failed=M rc=RC", then
# at most ten "NATIVE_FAIL <check name>" lines or a "NATIVE_ERROR ..." line when the suite
# could not produce a valid result. Never prints expected values of a check, only names.
set -uo pipefail

if [ "$#" -ne 2 ]; then
    echo "usage: $0 PARTICIPANT_DIR WORK_DIR" >&2
    exit 2
fi

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PARTICIPANT="$1"
WORK="$2"
LOG="$WORK/native_suite.log"
MODULES=(pg_codec supervision inputs twohand stroke valvemon crossmon scan)

mkdir -p "$WORK"

write_error() {
    local rc="$1"
    shift
    {
        echo "NATIVE_SUITE passed=0 failed=0 rc=$rc"
        local n=0
        local line
        for line in "$@"; do
            [ "$n" -ge 10 ] && break
            echo "$line"
            n=$((n + 1))
        done
    } >"$LOG"
}

# A participant module source is required for each of the eight modules.
for m in "${MODULES[@]}"; do
    if [ ! -f "$PARTICIPANT/src/$m.c" ]; then
        write_error 1 "NATIVE_ERROR missing src/$m.c"
        exit 0
    fi
done

rm -rf "$WORK/src" "$WORK/include" "$WORK/native_build"
mkdir -p "$WORK/src" "$WORK/include" "$WORK/native_build"

shopt -s nullglob
for f in "$PARTICIPANT/src/"*.c; do
    [ "$(basename "$f")" = "main.c" ] && continue
    cp "$f" "$WORK/src/"
done
for f in "$PARTICIPANT/src/"*.h; do
    cp "$f" "$WORK/src/"
done
if [ -d "$PARTICIPANT/include" ]; then
    for f in "$PARTICIPANT/include/"*.h; do
        cp "$f" "$WORK/include/"
    done
fi

# The trusted interface headers always win over the participant's copies.
cp "$HERE/include/pressguard.h" "$WORK/include/pressguard.h"
for m in "${MODULES[@]}"; do
    cp "$HERE/include/$m.h" "$WORK/src/$m.h"
done

SRCS=("$WORK/src/"*.c)
BUILD="$WORK/native_suite.build"
BIN="$WORK/native_build/test_gate"
if ! cc -std=c11 -Wall -Wextra -Werror -O2 -Wno-unused-function \
    -I"$WORK/include" -I"$WORK/src" \
    -o "$BIN" "$HERE/test_gate.c" "$HERE/test_gate_ext.c" "${SRCS[@]}" >"$BUILD" 2>&1; then
    first_err="$(grep -m 1 -iE 'error:|undefined reference' "$BUILD" || head -n 1 "$BUILD")"
    write_error 1 "NATIVE_ERROR compile: ${first_err}"
    exit 0
fi

nonce="$(od -An -N8 -tx1 /dev/urandom | tr -d ' \n')"
out="$WORK/native_suite.out"
timeout 120 "$BIN" "$nonce" >"$out" 2>&1
rc=$?

summary_line="$(grep -E "^SUMMARY nonce=${nonce} pass=[0-9]+ fail=[0-9]+$" "$out" | tail -n 1 || true)"
if [ -z "$summary_line" ]; then
    rc_err="$rc"
    [ "$rc_err" -ne 0 ] || rc_err=1
    write_error "$rc_err" "NATIVE_ERROR no SUMMARY line with the right nonce"
    exit 0
fi

passed="$(printf '%s\n' "$summary_line" | sed -n 's/.* pass=\([0-9]*\) fail=[0-9]*$/\1/p')"
failed="$(printf '%s\n' "$summary_line" | sed -n 's/.* pass=[0-9]* fail=\([0-9]*\)$/\1/p')"
expected="$(tr -d '[:space:]' <"$HERE/EXPECTED_TOTAL")"
total=$((passed + failed))
if [ "$total" -ne "$expected" ]; then
    rc_err="$rc"
    [ "$rc_err" -ne 0 ] || rc_err=1
    write_error "$rc_err" "NATIVE_ERROR summary total ${total} differs from expected ${expected}"
    exit 0
fi

{
    echo "NATIVE_SUITE passed=$passed failed=$failed rc=$rc"
    if [ "$failed" -ne 0 ]; then
        grep '^FAIL ' "$out" | head -n 10 | sed 's/^FAIL /NATIVE_FAIL /' || true
    fi
} >"$LOG"
exit 0