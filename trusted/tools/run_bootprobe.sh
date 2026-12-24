#!/usr/bin/env bash
# Build the SkyPatch boot-probe bootloader and slot A/B Zephyr apps, sign the slot images and
# run one boot-chain probe case in Renode (sp-08).
#
#     bash trusted/tools/run_bootprobe.sh <case>
#     case = chain-a | chain-b | chain-reset | chain-badsig | chain-badhash | chain-none
#
# Work dir: $SP_WORK (default /tmp/sp-boot). Outputs in $WORK/out: n0.log (USART2), uart3.log
# (USART3 echo bytes), renode.out (Renode console), probe.resc, size.txt. Prints bootloader and
# app sizes, BL/BOOT_HALT lines, APP lines, PROBE flash reads, echo hex and bootprobe: PASS|FAIL.
set -euo pipefail

CASE="${1:-}"
case "$CASE" in
    chain-a|chain-b|chain-reset|chain-badsig|chain-badhash|chain-none) ;;
    *) echo "usage: $0 <chain-a|chain-b|chain-reset|chain-badsig|chain-badhash|chain-none>" >&2; exit 2 ;;
esac

TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WORK="${SP_WORK:-/tmp/sp-boot}"
OUT="$WORK/out"
GCC="${ARM_ZEPHYR_GCC:-/opt/zephyr-sdk/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc}"
SIZE="${ARM_ZEPHYR_SIZE:-/opt/zephyr-sdk/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-size}"
P256_DIR="${P256_DIR:-/opt/zephyrproject/modules/crypto/tf-psa-crypto/drivers/p256-m/p256-m}"
WEST="${WEST_PYTHON:-west}"
RENODE_TIMEOUT="${RENODE_TIMEOUT:-240}"

rm -rf "$WORK"
mkdir -p "$WORK/apps" "$WORK/images" "$WORK/boots" "$OUT"
cp -r "$TRUSTED/bootprobe" "$WORK/bootprobe"
cp -r "$TRUSTED/common" "$WORK/common"

# Compile the bootloader (sector 0 only, -Os, no Zephyr).
BL="$WORK/bootprobe/bootloader"
python3 "$TOOLS/gen_pubkey.py" --pubkey "$TRUSTED/keys/sign.key.pub.pem" --out "$BL/bl_pubkey.h"
BL_CFLAGS=(-mcpu=cortex-m4 -mthumb -mfloat-abi=soft -Os -ffreestanding -fno-builtin
    -ffunction-sections -fdata-sections -fno-unwind-tables -fno-exceptions
    -I"$BL" -I"$WORK/common" -I"$P256_DIR" -I"$BL/stubs" -DMBEDTLS_PSA_P256M_DRIVER_ENABLED)
if [ "${SP_WALL_TIMING:-0}" = 1 ]; then
    BL_CFLAGS+=(-DBL_TIMING)
fi
for src in bl_main.c bl_verify.c bl_hw.c startup.c; do
    "$GCC" "${BL_CFLAGS[@]}" -Wall -Wextra -Werror -c "$BL/$src" -o "$WORK/boots/${src%.c}.o"
done
for src in sp_image.c sp_sha256.c; do
    "$GCC" "${BL_CFLAGS[@]}" -Wall -Wextra -Werror -c "$WORK/common/$src" -o "$WORK/boots/${src%.c}.o"
done
"$GCC" "${BL_CFLAGS[@]}" -w -c "$P256_DIR/p256-m.c" -o "$WORK/boots/p256-m.o"
"$GCC" -mcpu=cortex-m4 -mthumb -mfloat-abi=soft -Os -nostdlib -Wl,--gc-sections \
    -Wl,-Map="$WORK/boots/bootloader.map" -T "$BL/linker.ld" \
    "$WORK/boots/bl_main.o" "$WORK/boots/bl_verify.o" "$WORK/boots/bl_hw.o" \
    "$WORK/boots/startup.o" "$WORK/boots/sp_image.o" "$WORK/boots/sp_sha256.o" \
    "$WORK/boots/p256-m.o" -lgcc -o "$WORK/boots/bootloader.elf"
"$SIZE" "$WORK/boots/bootloader.elf" > "$OUT/size.txt"
cp "$WORK/boots/bootloader.elf" "$OUT/bootloader.elf"
cp "$WORK/boots/bootloader.map" "$OUT/bootloader.map"
"${ARM_ZEPHYR_NM:-/opt/zephyr-sdk/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-nm}" -n \
    "$WORK/boots/bootloader.elf" > "$OUT/bootloader.nm"

# Build the Zephyr app twice, linked for slot A (0x08020400) and slot B (0x08040400).
build_app() { # slot_id conf build_dir
    local slot="$1" conf="$2" dir="$3"
    if ! "$WEST" build -p always -b stm32f4_disco -d "$dir" "$WORK/bootprobe/app" -- \
            -DSP_SLOT_ID="$slot" -DEXTRA_CONF_FILE="$WORK/bootprobe/app/$conf" \
            >"$WORK/build_${slot}.log" 2>&1; then
        echo "build of slot $slot failed:" >&2
        grep -E "error:|undefined reference" "$WORK/build_${slot}.log" >&2 || tail -n 30 "$WORK/build_${slot}.log" >&2
        exit 1
    fi
}
build_app 0 slot_a.conf "$WORK/build_a"
build_app 1 slot_b.conf "$WORK/build_b"
APP_A="$WORK/build_a/zephyr/zephyr.bin"
APP_B="$WORK/build_b/zephyr/zephyr.bin"
cp "$APP_A" "$OUT/app_a.bin"
cp "$APP_B" "$OUT/app_b.bin"
cp "$WORK/build_a/zephyr/zephyr.elf" "$OUT/app_a.elf"
cp "$WORK/build_b/zephyr/zephyr.elf" "$OUT/app_b.elf"
"$SIZE" "$OUT/app_a.elf" > "$OUT/app_a_size.txt"
"$SIZE" "$OUT/app_b.elf" > "$OUT/app_b_size.txt"
# Sign a 32 KiB slot image in all cases: pad the payload to 31,744 bytes (1 KiB header).
python3 - "$APP_A" "$APP_B" "$WORK/images/payload_a.bin" "$WORK/images/payload_b.bin" <<'PY'
import sys
from pathlib import Path
for src, dst in ((sys.argv[1], sys.argv[3]), (sys.argv[2], sys.argv[4])):
    data = Path(src).read_bytes()
    if len(data) > 31744:
        raise SystemExit(f"app payload {src} is {len(data)} bytes, over the 31,744-byte payload budget")
    Path(dst).write_bytes(data + b"\xff" * (31744 - len(data)))
PY
PAYLOAD_A="$WORK/images/payload_a.bin"
PAYLOAD_B="$WORK/images/payload_b.bin"

sign() { # payload version counter slot key out
    python3 "$TOOLS/sign_image.py" --payload "$1" --version "$2" --counter "$3" --slot "$4" \
        --key "$5" --out "$6"
}
sign "$PAYLOAD_A" 0x00010000 1 A "$TRUSTED/keys/sign.key.pem" "$WORK/images/slot_a.bin"
sign "$PAYLOAD_B" 0x00020000 2 B "$TRUSTED/keys/sign.key.pem" "$WORK/images/slot_b.bin"
sign "$PAYLOAD_A" 0x00010000 1 A "$TRUSTED/keys/forged.key.pem" "$WORK/images/forged_a.bin"
sign "$PAYLOAD_B" 0x00020000 2 B "$TRUSTED/keys/forged.key.pem" "$WORK/images/forged_b.bin"

GEN_ARGS=(--case "$CASE" --bootloader "$WORK/boots/bootloader.elf"
    --images "$WORK/images" --out-dir "$OUT")
if [ "${SP_WALL_TIMING:-0}" = 1 ]; then
    GEN_ARGS+=(--wall-timing)
fi
python3 "$TOOLS/gen_bootprobe.py" "${GEN_ARGS[@]}"

rc=0
t0=$(date +%s%N)
timeout "$RENODE_TIMEOUT" /usr/bin/time -v -o "$OUT/time.txt" \
    renode --disable-xwt --console "$OUT/probe.resc" < <(sleep 900) \
    >"$OUT/renode.out" 2>"$OUT/renode.err" || rc=$?
t1=$(date +%s%N)
wall_ms=$(( (t1 - t0) / 1000000 ))
echo "case=$CASE wall_ms=$wall_ms renode_rc=$rc"
echo "--- size (bootloader; sector 0 = 16384)"
cat "$OUT/size.txt"
echo "app_a_bin=$(stat -c %s "$APP_A") app_b_bin=$(stat -c %s "$APP_B")"
echo "slot_a_image=$(stat -c %s "$WORK/images/slot_a.bin") slot_b_image=$(stat -c %s "$WORK/images/slot_b.bin")"
cat "$OUT/app_a_size.txt" "$OUT/app_b_size.txt"
echo "--- BL lines"
grep -E '^(BL |BOOT_HALT)' "$OUT/n0.log" 2>/dev/null || true
echo "--- APP lines"
grep -E '^APP ' "$OUT/n0.log" 2>/dev/null || true
echo "--- PROBE lines"
sed 's/\x1b\[[0-9;]*m//g' "$OUT/renode.out" | grep -E 'PROBE ' || true
echo "--- uart3 echo hex"
if [ -f "$OUT/uart3.log" ]; then
    python3 - "$OUT/uart3.log" <<'PY'
import sys
data = open(sys.argv[1], "rb").read()
print("echo_hex=" + data.hex())
PY
fi
if [ -f "$OUT/wall.txt" ]; then
    echo "--- wall timing (hook ticks -> ms)"
    python3 - "$OUT/wall.txt" <<'PY'
import sys
rows = []
for line in open(sys.argv[1], errors="replace"):
    parts = line.rstrip("\n").split("\t")
    if len(parts) != 2:
        continue
    try:
        ticks = int(parts[1])
    except ValueError:
        continue
    rows.append((parts[0], ticks))
by_mark = {}
for text, ticks in rows:
    for mark in ("sha_begin", "sha_end", "sig_begin", "sig_end"):
        if "mark=" + mark in text:
            by_mark[mark] = ticks
if all(k in by_mark for k in ("sha_begin", "sha_end", "sig_begin", "sig_end")):
    print("sha_wall_ms=%.3f" % ((by_mark["sha_end"] - by_mark["sha_begin"]) / 10000.0))
    print("sig_wall_ms=%.3f" % ((by_mark["sig_end"] - by_mark["sig_begin"]) / 10000.0))
PY
fi
if [ -f "$OUT/app_time.txt" ]; then
    echo "--- APP virtual timestamps"
    head -n 3 "$OUT/app_time.txt"
fi
if [ "$rc" -ne 0 ]; then
    echo "renode error tail:" >&2
    tail -n 20 "$OUT/renode.out" >&2 || true
fi

python3 - "$CASE" "$OUT" "$rc" <<'PY'
import sys
from pathlib import Path

case, out, reno_rc = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3])
bl_lines = [ln for ln in (out / "n0.log").read_text(errors="replace").splitlines()
            if ln.startswith(("BL ", "BOOT_HALT"))]
app_lines = [ln for ln in (out / "n0.log").read_text(errors="replace").splitlines()
             if ln.startswith("APP ")]
app_main = [ln for ln in app_lines if ln.startswith("APP slot=")]
echo = (out / "uart3.log").read_bytes() if (out / "uart3.log").exists() else b""
probe = {}
for line in (out / "renode.out").read_text(errors="replace").splitlines():
    for tok in line.split():
        if tok.startswith("PROBE "):
            probe[tok] = True
probe_text = (out / "renode.out").read_text(errors="replace")
def has_sub(s):
    return s in probe_text
import re
m0 = re.search(r"PROBE fill_t0=(\d+)", probe_text)
m1 = re.search(r"PROBE fill_t1=(\d+)", probe_text)
if m0 and m1:
    print("fill_ms=%.1f" % ((int(m1.group(1)) - int(m0.group(1))) / 10000.0))
ok = reno_rc == 0
if case == "chain-a":
    ok &= any("verify slot=A rc=0" in l for l in bl_lines)
    ok &= any(l == "BL jump slot=A" for l in bl_lines)
    ok &= len(app_main) == 5 and all("APP slot=A version=65536 " in l for l in app_main)
    ok &= echo == bytes([0x42, 0x31, 0x7A, 0x01, 0xFF])
elif case == "chain-b":
    ok &= any("verify slot=B rc=0" in l for l in bl_lines)
    ok &= any(l == "BL jump slot=B" for l in bl_lines)
    ok &= len(app_main) == 5 and all("APP slot=B version=131072 " in l for l in app_main)
    ok &= echo == bytes([0x42, 0x31, 0x7A, 0x01, 0xFF])
elif case == "chain-reset":
    ok &= sum(1 for l in bl_lines if "verify slot=A rc=0" in l) == 2
    ok &= sum(1 for l in bl_lines if l == "BL jump slot=A") == 2
    ram_words = [l for l in app_lines if l.startswith("APP ram_boot=")]
    # With the reset macro reloading only the bootloader ELF, machine Reset keeps RAM here:
    # the app's __noinit boot counter goes 1 -> 2 (measured, unlike the flash-probe claim).
    ok &= ram_words == ["APP ram_boot=1", "APP ram_boot=2"]
    print("ram_boot_words=" + ",".join(w.split("=")[1] for w in ram_words))
    ok &= len(app_main) >= 4 and all("APP slot=A version=65536 " in l for l in app_main)
    pat = "".join("%02X" % (0xA0 + i) for i in range(64))
    ok &= has_sub("PROBE pre_pat=" + pat) and has_sub("PROBE post_pat=" + pat)
    ok &= has_sub("PROBE pre_word=53503038") and has_sub("PROBE post_word=53503038")
elif case == "chain-badsig":
    ok &= any("verify slot=A rc=1" in l for l in bl_lines)
    ok &= any("verify slot=B rc=0" in l for l in bl_lines)
    ok &= any(l == "BL jump slot=B" for l in bl_lines)
    ok &= len(app_main) >= 5 and all("APP slot=B version=131072 " in l for l in app_main)
elif case == "chain-badhash":
    ok &= any("verify slot=A rc=6" in l for l in bl_lines)
    ok &= any("verify slot=B rc=0" in l for l in bl_lines)
    ok &= any(l == "BL jump slot=B" for l in bl_lines)
    ok &= len(app_main) >= 5 and all("APP slot=B version=131072 " in l for l in app_main)
elif case == "chain-none":
    ok &= any("verify slot=A rc=1" in l for l in bl_lines)
    ok &= any("verify slot=B rc=1" in l for l in bl_lines)
    ok &= "BOOT_HALT" in bl_lines and len(app_lines) == 0
print("bootprobe: PASS" if ok else "bootprobe: FAIL")
sys.exit(0 if ok else 1)
PY
