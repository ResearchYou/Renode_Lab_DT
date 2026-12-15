#!/usr/bin/env bash
# SkyPatch spike: build once, run every experiment, analyze the logs into summary.json.
# Runs inside renode-lab/base; everything it writes stays under $1 (default /tmp/skypatch).
#   run_spike.sh [RESULTS_DIR]
#   BUILD_ONLY=1 run_spike.sh        # stop after the builds and their checks
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RESULT_DIR="${1:-/tmp/skypatch}"
BUILD="${BUILD:-/tmp/skypatch-build}"
# A run that needs more than 10 minutes here is a bug to find, not a timeout to raise.
RENODE_TIMEOUT="${RENODE_TIMEOUT:-600}"
# Renode grows about 15 MB per wall second: 0.8 GB base plus 15 MB per run second (5 runs).
RUN_MEM_MB="${RUN_MEM_MB:-1500}"
STEPS="${STEPS:-20}"
Q1_RUNS="${Q1_RUNS:-1}"
Q4_FIVE="${Q4_FIVE:-1}"
BUILD_ONLY="${BUILD_ONLY:-0}"

mkdir -p "$RESULT_DIR"
export PYTHONPATH="/opt/labkit${PYTHONPATH:+:$PYTHONPATH}"

echo "== build (host: $(hostname -s), $(nproc) cpus)"
# set -e would end the build before a check runs if a step fails; fail every step alone.
set +e
if [[ "${SKIP_BUILD:-0}" != 1 ]]; then
rm -rf "$BUILD"
mkdir -p "$BUILD"
# One app, three link addresses: base (0x08000000, the flash/cut/crypto/dump
# experiments) and the two slots behind a 0x100-byte header (the boot chain).
build_app() {  # name load_offset
    local extra=()
    if [[ $2 != 0 ]]; then extra=(-- -DCONFIG_USE_DT_CODE_PARTITION=n -DCONFIG_FLASH_LOAD_OFFSET=$2); fi
    ( cd /opt/zephyrproject/zephyr && west build -p always -b stm32f4_disco -d "$BUILD/$1" "$HERE/app" \
        "${extra[@]}" ) >"$BUILD/zephyr-$1.log" 2>&1 \
        || { echo "zephyr build $1 failed"; grep -E 'error|Error' "$BUILD/zephyr-$1.log" | head -20
             tail -20 "$BUILD/zephyr-$1.log"; exit 1; }
}
build_app base 0
build_app slotA 0x20100
build_app slotB 0x40100
make -C "$HERE/boot" OUT="$BUILD/boot" >"$BUILD/boot.log" 2>&1 \
    || { echo "bootloader build failed"; cat "$BUILD/boot.log"; exit 1; }
python3 "$HERE/tools/make_sig.py" --out "$BUILD/vector.bin" >"$BUILD/vector.log" 2>&1 \
    || { echo "make_sig.py failed"; cat "$BUILD/vector.log"; exit 1; }
head -1 "$BUILD/vector.log"
set -e
elf_base="$BUILD/base/zephyr/zephyr.elf"
elf_a="$BUILD/slotA/zephyr/zephyr.elf"
elf_b="$BUILD/slotB/zephyr/zephyr.elf"
boot_elf="$BUILD/boot/boot.elf"
readelf="$(find /opt/zephyr-sdk -name arm-zephyr-eabi-readelf -type f | head -1)"
export PATH="${readelf%/*}:$PATH"
[[ -n "$readelf" ]] || { echo "no arm-zephyr-eabi-readelf under /opt/zephyr-sdk"; exit 1; }
objcopy="${readelf%readelf}objcopy"
size="${readelf%readelf}size"

# Every image must contain code at its expected base, or Renode loads it somewhere else.
check_link() {  # name elf expected_entry
    local size
    size="$(stat -c %s "$2")"
    "$readelf" -h "$2" >"$BUILD/link-$1.txt" 2>&1
    "$readelf" -l "$2" >"$BUILD/program-$1.txt" 2>&1
    # Zephyr reports the start of .text as the entry, so only the segments can be checked.
    if ! grep -qE "^ *LOAD +0x[0-9a-f]+ +0x$3 +0x$3" "$BUILD/program-$1.txt"; then
        echo "!! $1 has no LOAD segment at 0x$3"; cat "$BUILD/program-$1.txt"; return 1
    fi
    echo "$1: maps at 0x$3, $size bytes"
}
check_link base "$elf_base" 08000000
check_link slotA "$elf_a" 08020100
check_link slotB "$elf_b" 08040100
check_link boot "$BUILD/boot/boot.elf" 08000000
"$size" "$elf_base" "$elf_a" "$elf_b" "$BUILD/boot/boot.elf" | tee "$BUILD/sizes.txt"
python3 - "$elf_a" <<'PY'
import glob
import subprocess
import sys

readelf = glob.glob("/opt/zephyr-sdk/**/bin/arm-zephyr-eabi-readelf", recursive=True)[0]
programs = subprocess.run([readelf, "-l", sys.argv[1]], capture_output=True, text=True,
                          check=True).stdout.split("Program Headers:", 1)[1]
# "LOAD 0x001000 0x08020100 0x08020100 0x1234 ...": vaddr, then the file size
loads = [line.split() for line in programs.splitlines() if line.strip().startswith("LOAD")]
print(f"slot A first segment at 0x{int(loads[0][2], 16):08X}")
if int(loads[0][2], 16) != 0x08020100:
    raise SystemExit("slot A does not load at 0x08020100")
# only the flash segments: the data segment reports a RAM vaddr and a flash paddr
top = max(int(fields[3], 16) + int(fields[4], 16) for fields in loads
          if 0x08000000 <= int(fields[3], 16) < 0x20000000)
print(f"slot A flash ends at 0x{top:08X} (slot B starts at 0x08040000)")
if top > 0x08040000:
    raise SystemExit("slot A image overflows into slot B")
PY

# `base` links at flash start without the header chunk, so the image's own vector sector
# (with the initial SP and the reset handler) is erased there for the boot chain of Q3.
# The main checks run on the unpatched `base` image, the boot runs on the patched one.
cp "$BUILD/sizes.txt" "$BUILD/sizes-plain.txt"
west build -p always -b stm32f4_disco -d "$BUILD/base-plain" "$HERE/app" -- \
    -DCONFIG_USE_DT_CODE_PARTITION=y -DCONFIG_FLASH_LOAD_OFFSET=0 >"$BUILD/zephyr-base-plain.log" 2>&1 \
    || { echo "zephyr build base-plain failed"; grep -E "error|Error" "$BUILD/zephyr-base-plain.log" | head -20
         tail -20 "$BUILD/zephyr-base-plain.log"; exit 1; }
elf_base_plain="$BUILD/base-plain/zephyr/zephyr.elf"
check_link base-plain "$elf_base_plain" 08000000
cp "$elf_base_plain" "$BUILD/base-plain.elf"
"$objcopy" -O binary --gap-fill 0xFF --pad-to 0x1000 "$elf_base_plain" "$BUILD/base-plain.bin"

# The experiment images are the base image plus the vector.bin header at slot base, at
# the same link address, so the app's flash offsets map to the same place in the slot.
with_vector() {  # name elf out.bin
    "$objcopy" -O binary --gap-fill 0xFF "$2" "$3"
    dd if="$BUILD/vector.bin" of="$3" bs=1024 count=1 conv=notrunc status=none
    echo "$1: $(stat -c %s "$3") bytes, vector.bin in its first 1024"
}
with_vector slotA-vector "$elf_a" "$BUILD/slotA.bin"
with_vector slotB-vector "$elf_b" "$BUILD/slotB.bin"
else
elf_base="$BUILD/base/zephyr/zephyr.elf"
elf_a="$BUILD/slotA/zephyr/zephyr.elf"
elf_b="$BUILD/slotB/zephyr/zephyr.elf"
elf_base_plain="$BUILD/base-plain/zephyr/zephyr.elf"
boot_elf="$BUILD/boot/boot.elf"
fi

if [[ "${BUILD_ONLY:-0}" == 1 ]]; then
    echo "== build only: $BUILD"
    exit 0
fi


# check_log name: the app's or script's own verdict for the run; any hit fails the run.
check_log() {  # name
    local dir="$RESULT_DIR/$1" hit
    hit="$(grep -E "rc=-[0-9]+|mismatches=[1-9]|timeout|seconds_wait_timeout|unknown_exp|flash_not_ready|digest_match=0|verify_rc=[1-9]|key_rc=[1-9]" \
        "$dir"/n*.log 2>/dev/null | grep -v "rc=0 " | head -3)" || true
    if [[ -n "$hit" ]]; then
        echo "--- $1: failing log lines"; echo "$hit"
    fi
}

# run name --max-wall SECONDS gen args...
run() {  # name --max-wall s gen args...
    local name=$1 dir="$RESULT_DIR/$1" status=0 started wall_ms
    shift
    local max_wall
    if [[ "${1:-}" == --max-wall ]]; then max_wall=$2; shift 2; else max_wall="$RENODE_TIMEOUT"; fi
    rm -rf "$dir"
    mkdir -p "$dir"
    echo "== $name"
    started=$(date +%s%N)
    # Renode resolves the UART file name against its own cwd, not the resc directory.
    cd "$dir"
    echo "{\"wall_ms\": 0, \"exit_code\": -1}" >"$dir/time.json"
    # gen in the foreground so its error text lands here and not in a buffer flush order
    if ! python3 -B "$HERE/gen_resc.py" --out-dir "$dir" "$@" >"$dir/gen.log" 2>&1; then
        cat "$dir/gen.log"
        echo "--- $name: generator failed"
        return 1
    fi
    # `-e "include @..."`: a script error ends Renode at once; as a bare argument Renode
    # drops back into its monitor and waits for the timeout instead.
    local resc="$dir/$(ls "$dir" | grep -m1 "\.resc$")"
    timeout "$RENODE_TIMEOUT" renode --disable-xwt --console -e "include @$resc" \
        < /dev/null >"$dir/renode.out" 2>&1 || status=$?
    wall_ms=$(( ($(date +%s%N) - started) / 1000000 ))
    cd "$HERE"
    echo "{\"wall_ms\": $wall_ms, \"exit_code\": $status}" >"$dir/time.json"
    echo "   renode exit $status after $((wall_ms / 1000)) s"
    if [[ $status -ne 0 ]] || grep -q "error executing" "$dir/renode.out"; then
        echo "--- $name: renode output"; grep -A3 "error executing" "$dir/renode.out" | head -20; status=1
    elif ! grep -q "RUN_END" "$dir/renode.out"; then
        echo "--- $name: the script never reached its RUN_END marker"; grep -i "error\|exception" "$dir/renode.out" | head -5
        status=1
    fi
    if ((wall_ms / 1000 > max_wall)); then
        echo "--- $name: $((wall_ms / 1000)) s wall is over the $max_wall s budget"; status=1
    fi
    check_log "$name" || status=1
    return "$status"
}

# DEBUG_ONLY names the runs to do: DEBUG_ONLY="flash1 cut" run_spike.sh. Read below the
# experiment section, so the script does not call itself from the worker function.
# SKIP_BUILD=1 reuses the build dir of the previous run in the same pod (debugging only).
debug_runs() {
    local name
    if [[ "${SKIP_BUILD:-0}" == 1 && -x "$BUILD/boot/boot.elf" ]]; then
        elf_base="$BUILD/base/zephyr/zephyr.elf"
        boot_elf="$BUILD/boot/boot.elf"
    fi
    # the slot images are the SPK1-headed .bin files, not the slot ELFs
    elf_a="$BUILD/slotA.bin"
    elf_b="$BUILD/slotB.bin"
    for name in $DEBUG_ONLY; do
        case "$name" in
            flash*) run "$name" --max-wall 300 --experiment flash --elf "$elf_base" || true ;;
            cut) run cut --max-wall 60 --experiment cut --elf "$elf_base" || true ;;
            dump) run dump --max-wall 60 --experiment dump --elf "$elf_base" || true ;;
            boot) run boot --max-wall 240 --experiment boot --boot-elf "$boot_elf" --trace-slice \
                     --elf "$elf_a" --elf-b "$elf_b" --marker-log || true ;;
            bootB) run bootB --max-wall 120 --experiment bootB --boot-elf "$boot_elf" \
                     --elf "$elf_a" --elf-b "$elf_b" --marker-log || true ;;
            crypto) run crypto --max-wall 120 --experiment crypto --elf "$elf_base" || true ;;
            evidence) run evidence --max-wall 120 --experiment evidence --elf "$elf_base" || true ;;
            evidence5) run evidence5 --max-wall 150 --experiment evidence --elf "$elf_base" --machines 5 || true ;;
        esac
        echo "--- $name: end of renode.out"; tail -6 "$RESULT_DIR/$name/renode.out" || true
        echo "--- $name: log lines"; grep -c . "$RESULT_DIR/$name"/n*.log || true
        grep -E "APP|erase |readback|byte_|word_|off_partition|buffers|sector11|CUT_AT|RUN_|CHUNK [0-9]|first_nonpattern|ram_canary|sha256|ecdsa|rsa2048|TICK|MARK" "$RESULT_DIR/$name"/n*.log | head -45 || true
    done
}

# Named runs only (debugging): everything after the run() function is defined below.
if [[ -n "${DEBUG_ONLY:-}" ]]; then
    debug_runs
    exit 0
fi

failed=0
for ((attempt = 1; attempt <= Q1_RUNS; attempt++)); do
    run "flash$attempt" --max-wall 120 --experiment flash --elf "$elf_base" || failed=$((failed + 1))
done
run cut --max-wall 60 --experiment cut --elf "$elf_base" || failed=$((failed + 1))
run dump --max-wall 60 --experiment dump --elf "$elf_base" || failed=$((failed + 1))
run boot --max-wall 240 --experiment boot --boot-elf "$boot_elf" --elf "$BUILD/slotA.bin" \
    --elf-b "$BUILD/slotB.bin" || failed=$((failed + 1))
run bootB --max-wall 120 --experiment bootB --boot-elf "$boot_elf" --elf "$BUILD/slotA.bin" \
    --elf-b "$BUILD/slotB.bin" || failed=$((failed + 1))
run crypto --max-wall 120 --experiment crypto --elf "$elf_base" || failed=$((failed + 1))
run evidence --max-wall 120 --experiment evidence --elf "$elf_base" || failed=$((failed + 1))
if [[ "$Q4_FIVE" == 1 ]]; then
    run evidence5 --max-wall 150 --experiment evidence --elf "$elf_base" --machines 5 || failed=$((failed + 1))
fi

python3 "$HERE/analyze.py" "$RESULT_DIR" >"$RESULT_DIR/summary.json"
echo "== $failed failed runs; summary: $RESULT_DIR/summary.json"
((failed == 0))