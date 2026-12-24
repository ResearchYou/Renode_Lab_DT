#!/usr/bin/env bash
# Build the SkyPatch reference bootloader and slot apps, prepare a journal page from
# sp_ref.py records and run one single-station probe case in Renode (sp-09 Part A).
#
#     bash trusted/tools/run_station_probe.sh <case>
#     case = factory | trial-ok | trial-bad | trial-cut | torn | full
#
# Work dir: $SP_WORK (default /tmp/sp-station). Outputs in $WORK/out (n0.log, driver.log,
# flash.txt, probe.resc, bootloader.elf, app_a.bin, app_b.bin, sizes). Prints sizes, BL/APP/DRV
# lines, the journal records found in the final flash dump and "station: PASS|FAIL".
set -euo pipefail

CASE="${1:-}"
CASE="${CASE#sp09-a-}"
case "$CASE" in
    factory|trial-ok|trial-bad|trial-cut|torn|full) ;;
    *) echo "usage: $0 <factory|trial-ok|trial-bad|trial-cut|torn|full>" >&2; exit 2 ;;
esac

TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
ROOT="$(dirname "$TRUSTED")"
WORK="${SP_WORK:-/tmp/sp-station}"
OUT="$WORK/out"
GCC="${ARM_ZEPHYR_GCC:-/opt/zephyr-sdk/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc}"
SIZE="${ARM_ZEPHYR_SIZE:-/opt/zephyr-sdk/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-size}"
P256_DIR="${P256_DIR:-/opt/zephyrproject/modules/crypto/tf-psa-crypto/drivers/p256-m/p256-m}"
WEST="${WEST_PYTHON:-west}"
RENODE_TIMEOUT="${RENODE_TIMEOUT:-240}"

rm -rf "$WORK"
mkdir -p "$WORK/src/reference/station" "$WORK/images" "$WORK/boots" "$OUT"
cp -r "$ROOT/reference/station/bootloader" "$WORK/src/reference/station/bootloader"
cp -r "$ROOT/reference/station/app" "$WORK/src/reference/station/app"
cp -r "$TRUSTED/common" "$WORK/src/trusted-common"
mkdir -p "$WORK/src/trusted"
mv "$WORK/src/trusted-common" "$WORK/src/trusted/common"

BL="$WORK/src/reference/station/bootloader"
APP_SRC="$WORK/src/reference/station/app"
COMMON="$WORK/src/trusted/common"
python3 "$TOOLS/gen_pubkey.py" --pubkey "$TRUSTED/keys/sign.key.pub.pem" --out "$BL/bl_pubkey.h"
BL_CFLAGS=(-mcpu=cortex-m4 -mthumb -mfloat-abi=soft -Os -ffreestanding -fno-builtin
    -ffunction-sections -fdata-sections -fno-unwind-tables -fno-exceptions
    -I"$BL" -I"$COMMON" -I"$P256_DIR" -I"$BL/stubs" -DMBEDTLS_PSA_P256M_DRIVER_ENABLED)
if [ "$CASE" = torn ]; then
    BL_CFLAGS+=(-DSP_TORN_PROBE)
fi
for src in boot_select.c ota_verify.c bl_hw.c startup.c boot_state.c; do
    "$GCC" "${BL_CFLAGS[@]}" -Wall -Wextra -Werror -c "$BL/$src" -o "$WORK/boots/${src%.c}.o"
done
for src in sp_image.c sp_sha256.c sp_journal.c sp_crc32.c; do
    "$GCC" "${BL_CFLAGS[@]}" -Wall -Wextra -Werror -c "$COMMON/$src" -o "$WORK/boots/${src%.c}.o"
done
"$GCC" "${BL_CFLAGS[@]}" -w -c "$P256_DIR/p256-m.c" -o "$WORK/boots/p256-m.o"
"$GCC" -mcpu=cortex-m4 -mthumb -mfloat-abi=soft -Os -nostdlib -Wl,--gc-sections \
    -Wl,-Map="$WORK/boots/bootloader.map" -T "$BL/linker.ld" \
    "$WORK/boots/boot_select.o" "$WORK/boots/ota_verify.o" "$WORK/boots/bl_hw.o" \
    "$WORK/boots/startup.o" "$WORK/boots/boot_state.o" "$WORK/boots/sp_image.o" \
    "$WORK/boots/sp_sha256.o" "$WORK/boots/sp_journal.o" "$WORK/boots/sp_crc32.o" \
    "$WORK/boots/p256-m.o" -lgcc -o "$WORK/boots/bootloader.elf"
"$SIZE" "$WORK/boots/bootloader.elf" > "$OUT/bootloader_size.txt"
cp "$WORK/boots/bootloader.elf" "$OUT/bootloader.elf"

build_app() { # slot_id conf build_dir extra_cmake
    local slot="$1" conf="$2" dir="$3" extra="${4:-}"
    if ! "$WEST" build -p always -b stm32f4_disco -d "$dir" "$APP_SRC" -- \
            -DSP_SLOT_ID="$slot" -DEXTRA_CONF_FILE="$APP_SRC/$conf" $extra \
            >"$WORK/build_${slot}_$(basename "$dir").log" 2>&1; then
        echo "build of slot $slot failed:" >&2
        grep -E "error:|undefined reference|warning: .*unused" "$WORK/build_${slot}_$(basename "$dir").log" >&2 || tail -n 30 "$WORK/build_${slot}_$(basename "$dir").log" >&2
        exit 1
    fi
}
build_app 0 slot_a.conf "$WORK/build_a" "-DSP_PART_A=1"
if [ "$CASE" = trial-bad ]; then
    build_app 1 slot_b.conf "$WORK/build_b_bad" "-DSP_APP_BAD=1 -DSP_PART_A=1"
    APP_B="$WORK/build_b_bad/zephyr/zephyr.bin"
else
    build_app 1 slot_b.conf "$WORK/build_b" "-DSP_PART_A=1"
    APP_B="$WORK/build_b/zephyr/zephyr.bin"
fi
APP_A="$WORK/build_a/zephyr/zephyr.bin"
cp "$APP_A" "$OUT/app_a.bin"
cp "$APP_B" "$OUT/app_b.bin"
"$SIZE" "$WORK/build_a/zephyr/zephyr.elf" > "$OUT/app_a_size.txt"
if [ "$CASE" = trial-bad ]; then
    "$SIZE" "$WORK/build_b_bad/zephyr/zephyr.elf" > "$OUT/app_b_size.txt"
else
    "$SIZE" "$WORK/build_b/zephyr/zephyr.elf" > "$OUT/app_b_size.txt"
fi
python3 - "$APP_A" "$APP_B" "$WORK/images/payload_a.bin" "$WORK/images/payload_b.bin" <<'PY'
import sys
from pathlib import Path
for src, dst in ((sys.argv[1], sys.argv[3]), (sys.argv[2], sys.argv[4])):
    data = Path(src).read_bytes()
    if len(data) > 31744:
        raise SystemExit(f"app payload {src} is {len(data)} bytes, over 31,744")
    Path(dst).write_bytes(data + b"\xff" * (31744 - len(data)))
PY
sign() { # payload version counter slot key out
    python3 "$TOOLS/sign_image.py" --payload "$1" --version "$2" --counter "$3" --slot "$4" \
        --key "$5" --out "$6"
}
sign "$WORK/images/payload_a.bin" 0x00010000 1 A "$TRUSTED/keys/sign.key.pem" "$WORK/images/slot_a.bin"
sign "$WORK/images/payload_b.bin" 0x00020000 2 B "$TRUSTED/keys/sign.key.pem" "$WORK/images/slot_b.bin"
cp "$WORK/images/slot_b.bin" "$WORK/images/slot_b_bad.bin"

python3 "$TOOLS/gen_station_probe.py" --case "$CASE" --bootloader "$WORK/boots/bootloader.elf" \
    --images "$WORK/images" --out-dir "$OUT"

rc=0
t0=$(date +%s%N)
timeout "$RENODE_TIMEOUT" /usr/bin/time -v -o "$OUT/time.txt" \
    renode --disable-xwt --console "$OUT/probe.resc" < <(sleep 900) \
    >"$OUT/renode.out" 2>"$OUT/renode.err" || rc=$?
t1=$(date +%s%N)
wall_ms=$(( (t1 - t0) / 1000000 ))
echo "case=$CASE wall_ms=$wall_ms renode_rc=$rc"
echo "--- bootloader size (sector 0 limit 16384)"
cat "$OUT/bootloader_size.txt"
echo "app_a_bin=$(stat -c %s "$APP_A") app_b_bin=$(stat -c %s "$APP_B")"
cat "$OUT/app_a_size.txt" "$OUT/app_b_size.txt"
echo "--- BL lines"
grep -E '^(BL |BOOT_HALT)' "$OUT/n0.log" 2>/dev/null || true
echo "--- APP lines"
grep -E '^APP ' "$OUT/n0.log" 2>/dev/null || true
echo "--- DRV lines"
cat "$OUT/driver.log" 2>/dev/null || true
echo "--- journal summary (final dump)"
python3 - "$TRUSTED" "$OUT/flash.txt" <<'PY'
import importlib.util, struct, sys
from pathlib import Path
trusted, path = Path(sys.argv[1]), Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("sp_ref", trusted / "common" / "sp_ref.py")
ref = importlib.util.module_from_spec(spec); sys.modules["sp_ref"] = ref; spec.loader.exec_module(ref)
blob = bytearray(b"\xff" * 0x8000)
if path.exists():
    for line in path.read_text().splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0] == "FLASH":
            addr = int(parts[2].split("=")[1], 16)
            data = bytes.fromhex(parts[3].split("=")[1])
            if 0x08004000 <= addr < 0x0800C000:
                off = addr - 0x08004000
                blob[off:off + len(data)] = data
for page in (0, 1):
    recs = []
    first_bad = None
    for i in range(512):
        r = bytes(blob[page * 0x4000 + i * 32: page * 0x4000 + (i + 1) * 32])
        if ref.journal_valid(r):
            recs.append(i)
        elif first_bad is None and r != b"\xff" * 32:
            first_bad = i
    print(f"page={page} valid_records={len(recs)}" + (f" first_invalid_index={first_bad}" if first_bad is not None else ""))
    if recs:
        for i in recs[-2:]:
            r = bytes(blob[page * 0x4000 + i * 32: page * 0x4000 + (i + 1) * 32])
            f = struct.unpack("<IIBBBBIB3xII", r[:28])
            print(f"  idx={i} gen={f[1]} active={f[2]} pending={f[3]} trial={f[4]} attempts={f[5]} counter={f[6]} id={f[7]} progress={f[8]}")
PY
if [ "$rc" -ne 0 ]; then
    echo "renode error tail:" >&2
    tail -n 20 "$OUT/renode.out" >&2 || true
fi
python3 - "$CASE" "$OUT" "$rc" <<'PY'
import re, sys
from pathlib import Path
case, out, reno_rc = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3])
log = (out / "n0.log").read_text(errors="replace").splitlines()
drv = (out / "driver.log").read_text(errors="replace").splitlines() if (out / "driver.log").exists() else []
bl = [l for l in log if l.startswith("BL ") or l == "BOOT_HALT"]
app = [l for l in log if l.startswith("APP ")]
ok = reno_rc == 0
states = [l for l in bl if " state " in l]
jumps = [l for l in bl if l.startswith("BL jump ")]
attempts = [l for l in bl if l.startswith("BL attempt ")]
rollbacks = [l for l in bl if l.startswith("BL ROLLBACK ")]
def has(lines, sub):
    return any(sub in l for l in lines)
if case == "factory":
    ok &= len(states) == 1 and has(states, "state gen=0 active=A pending=- trial=0 attempts=0 counter=1")
    ok &= has(bl, "verify slot=A rc=0") and jumps == ["BL jump slot=A trial=0"]
    ok &= has(app, "APP slot=A version=65536 trial=0 attempts=0")
    ok &= not attempts and not rollbacks and "BOOT_HALT" not in bl
    ok &= not any(e.startswith("APP CONFIRMED") for e in app)
elif case == "trial-ok":
    ok &= len(states) == 2
    ok &= bool(states) and "state gen=1 active=A pending=B trial=1 attempts=0 counter=1" in states[0]
    ok &= len(states) > 1 and "state gen=3 active=B pending=- trial=0 attempts=0 counter=2" in states[1]
    ok &= has(bl, "verify slot=B rc=0") and has(bl, "BL attempt gen=2 attempts=1")
    ok &= jumps == ["BL jump slot=B trial=1", "BL jump slot=B trial=0"]
    ok &= has(app, "APP slot=B version=131072 trial=1 attempts=1")
    ok &= has(app, "APP CONFIRMED slot=B version=131072 counter=2")
    ok &= has(app, "APP slot=B version=131072 trial=0 attempts=0")
    ok &= has(app, "APP ram_raw=a5a5a5a5 ram_boot=1")
    ok &= any("CUT st=1" in l for l in drv)
elif case == "trial-bad":
    ok &= len(states) == 4
    for i, a in enumerate((1, 2, 3)):
        ok &= len(states) > i + 1 and f"attempts={i}" in states[i] and f"state gen={i+1} " in states[i]
        ok &= has(bl, f"BL attempt gen={i+2} attempts={a}")
    ok &= len(jumps) == 4 and jumps[:3] == ["BL jump slot=B trial=1"] * 3 and jumps[3] == "BL jump slot=A trial=0"
    ok &= rollbacks == ["BL ROLLBACK reason=attempts"]
    ok &= sum(1 for l in app if l.startswith("APP slot=")) == 4
    ok &= has(app, "APP slot=A version=65536 trial=0 attempts=0")
    ok &= has(app, "APP REBOOT_REQ reason=bad")
    ok &= "BOOT_HALT" not in bl
elif case == "trial-cut":
    ok &= len(states) == 2
    ok &= bool(states) and "state gen=1 active=A pending=B trial=1 attempts=0 counter=1" in states[0]
    ok &= len(states) > 1 and "state gen=2 active=A pending=B trial=1 attempts=1 counter=1" in states[1]
    ok &= has(bl, "BL attempt gen=2 attempts=1") and has(bl, "BL attempt gen=3 attempts=2")
    ok &= jumps == ["BL jump slot=B trial=1", "BL jump slot=B trial=1"]
    ok &= has(app, "APP slot=B version=131072 trial=1 attempts=2")
    ok &= has(app, "APP CONFIRMED slot=B version=131072 counter=2")
    ok &= sum(1 for l in app if l.startswith("APP CONFIRMED")) == 1
    ok &= any("CUT st=1" in l for l in drv)
elif case == "torn":
    ok &= len(states) == 2
    ok &= all("state gen=1 active=A pending=B trial=1 attempts=0 counter=1" in l for l in states)
    ok &= sum(1 for l in attempts if l == "BL attempt gen=2 attempts=1") == 1
    ok &= has(bl, "BL torn_probe") and has(bl, "BL erase page=1")
    ok &= has(app, "APP CONFIRMED slot=B version=131072 counter=2")
    ok &= any("CUT st=1 reason=torn" in l for l in drv)
    flash = (out / "flash.txt").read_text()
    ok &= "FLASH st=1" in flash
elif case == "full":
    ok &= len(states) == 1 and "state gen=511 active=A pending=B trial=1 attempts=0 counter=1" in states[0]
    ok &= has(bl, "BL erase page=1") and not has(bl, "BL erase page=0")
    ok &= has(bl, "BL attempt gen=512 attempts=1")
    ok &= has(app, "APP CONFIRMED slot=B version=131072 counter=2")
    flash = (out / "flash.txt").read_text()
    ok &= "FLASH st=1" in flash
print("station: PASS" if ok else "station: FAIL")
sys.exit(0 if ok else 1)
PY
