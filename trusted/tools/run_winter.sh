#!/usr/bin/env bash
# Build the SkyPatch gateway and station firmware, make the images, write the winter .resc
# (three stations, plan offers, the st-A/st-B/st-C power cuts and the final flash dumps) and
# run Renode (sp-06). STATION=teststation (default) or STATION=reference (sp-09).
# Cut knobs (environment, read by gen_resc_run.py): SP_CUT_A_PCT (default 40),
# SP_CUT_B_MS (default 0, after st-B's first trial HELLO), SP_CUT_C_MS (default 2, after
# st-C's RESULT ok frame was sent; the hook fires on the gateway rx line about 1.3 ms later).
#
#     STATION=reference bash trusted/tools/run_winter.sh
#
# Work dir: $SP_WORK (default /tmp/sp-winter). Outputs under $WORK/run: n3.log, n0.log..n2.log,
# driver.log (three DRV lines), flash.txt (12 FLASH blocks).
set -euo pipefail
export CMAKE_BUILD_PARALLEL_LEVEL="${CMAKE_BUILD_PARALLEL_LEVEL:-2}"

TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
ROOT="$(dirname "$TRUSTED")"
STATION="${STATION:-teststation}"
WORK="${SP_WORK:-/tmp/sp-winter}"
WEST="${WEST_PYTHON:-west}"
RENODE_TIMEOUT="${RENODE_TIMEOUT:-2400}"
MODE="${SP_RENODE_MODE:-hold}"
GCC="${ARM_ZEPHYR_GCC:-/opt/zephyr-sdk/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc}"
SIZE="${ARM_ZEPHYR_SIZE:-/opt/zephyr-sdk/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-size}"
P256_DIR="${P256_DIR:-/opt/zephyrproject/modules/crypto/tf-psa-crypto/drivers/p256-m/p256-m}"

rm -rf "$WORK"
mkdir -p "$WORK/run" "$WORK/apps" "$WORK/images"

build_one() {
    local app="$1" dir extra
    dir="${2:-$WORK/apps/$app}"
    extra="${3:-}"
    "$WEST" build -p always -b stm32f4_disco -d "$WORK/apps/$app/build" "$dir" -- $extra \
        >"$WORK/$app.build.log" 2>&1
}

check_builds() {
    local failed=0
    for app in "$@"; do
        if [ ! -f "$WORK/apps/$app/build/zephyr/zephyr.elf" ]; then
            echo "build of $app failed:" >&2
            grep -E "error:|undefined reference" "$WORK/$app.build.log" >&2 || \
                tail -n 30 "$WORK/$app.build.log" >&2
            failed=1
        fi
    done
    if [ "$failed" -ne 0 ]; then exit 1; fi
}

build() {
    local app="$1" extra="${2:-}"
    build_one "$app" "$WORK/apps/$app" "$extra" || true
    check_builds "$app"
}

t_build0=$(date +%s%N)
if [ "$STATION" = reference ]; then
    mkdir -p "$WORK/src/reference/station" "$WORK/src/trusted" "$WORK/boots"
    cp -r "$ROOT/reference/station/bootloader" "$WORK/src/reference/station/bootloader"
    cp -r "$ROOT/reference/station/app" "$WORK/src/reference/station/app"
    cp -r "$TRUSTED/common" "$WORK/src/trusted/common"
    cp -r "$TRUSTED/common" "$WORK/apps/common"
    cp -r "$TRUSTED/gateway" "$WORK/apps/gateway"
    cp -r "$TRUSTED/raider" "$WORK/apps/raider"
    BL="$WORK/src/reference/station/bootloader"
    APP_SRC="$WORK/src/reference/station/app"
    COMMON="$WORK/src/trusted/common"
    python3 "$TOOLS/gen_pubkey.py" --pubkey "$TRUSTED/keys/sign.key.pub.pem" --out "$BL/bl_pubkey.h"
    CACHE="${SP_TRUSTED_CACHE:-$TRUSTED/cache}"
    tb=$(date +%s%N)
    BL_CFLAGS=(-mcpu=cortex-m4 -mthumb -mfloat-abi=soft -Os -ffreestanding -fno-builtin
        -ffunction-sections -fdata-sections -fno-unwind-tables -fno-exceptions
        -I"$BL" -I"$COMMON" -I"$P256_DIR" -I"$BL/stubs" -DMBEDTLS_PSA_P256M_DRIVER_ENABLED)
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
    "$SIZE" "$WORK/boots/bootloader.elf" | tee "$WORK/bootloader_size.txt"
    echo "build_target bootloader ms=$(( ($(date +%s%N) - tb) / 1000000 ))"
    for spec in "gateway:gateway:" "raider:raider:"; do
        tag="${spec%%:*}"; rest="${spec#*:}"; dir="${rest%%:*}"
        key=$(python3 "$TOOLS/trusted_cache.py" key "$TRUSTED" "$tag")
        cached="$CACHE/$tag-$key.elf"
        if [ -f "$cached" ]; then
            mkdir -p "$WORK/apps/$tag/build/zephyr"
            cp "$cached" "$WORK/apps/$tag/build/zephyr/zephyr.elf"
            echo "build_target $tag ms=0 cached=1 key=$key"
            continue
        fi
        tb=$(date +%s%N)
        build_one "$tag" "$WORK/apps/$dir" "" || true
        check_builds "$tag"
        mkdir -p "$CACHE"
        cp "$WORK/apps/$tag/build/zephyr/zephyr.elf" "$cached"
        echo "build_target $tag ms=$(( ($(date +%s%N) - tb) / 1000000 )) cached=0 key=$key"
    done
    app_key=$(python3 "$TOOLS/trusted_cache.py" appkey "$ROOT")
    for spec in "a:0:a:" "b:1:b:" "bad_a:0:a:-DSP_APP_BAD=1"; do
        tag="${spec%%:*}"; rest="${spec#*:}"; slot="${rest%%:*}"; rest="${rest#*:}"
        conf="${rest%%:*}"; extra="${rest#*:}"
        cached_elf="$CACHE/app_$tag-$app_key.elf"
        cached_bin="$CACHE/app_$tag-$app_key.bin"
        if [ -f "$cached_elf" ] && [ -f "$cached_bin" ]; then
            mkdir -p "$WORK/apps/app_$tag/build/zephyr"
            cp "$cached_elf" "$WORK/apps/app_$tag/build/zephyr/zephyr.elf"
            cp "$cached_bin" "$WORK/apps/app_$tag/build/zephyr/zephyr.bin"
            echo "build_target app_$tag ms=0 cached=1 key=$app_key"
            continue
        fi
        tb=$(date +%s%N)
        build_one "app_$tag" "$APP_SRC" "-DSP_SLOT_ID=$slot -DEXTRA_CONF_FILE=$APP_SRC/slot_$conf.conf $extra" || true
        check_builds "app_$tag"
        mkdir -p "$CACHE"
        cp "$WORK/apps/app_$tag/build/zephyr/zephyr.elf" "$cached_elf"
        cp "$WORK/apps/app_$tag/build/zephyr/zephyr.bin" "$cached_bin"
        echo "build_target app_$tag ms=$(( ($(date +%s%N) - tb) / 1000000 )) cached=0 key=$app_key"
    done
    for tag in a b bad_a; do
        cp "$WORK/apps/app_$tag/build/zephyr/zephyr.bin" "$WORK/apps/app_$tag.bin"
        echo "app_${tag}_bin=$(stat -c %s "$WORK/apps/app_$tag.bin")"
        "$SIZE" "$WORK/apps/app_$tag/build/zephyr/zephyr.elf" | tee "$WORK/app_$tag.size.txt"
    done
    tb=$(date +%s%N)
    SP_REFERENCE_APPS="$WORK/apps" bash "$TOOLS/make_images.sh" "$WORK/images" >"$WORK/images.txt"
    echo "build_target images ms=$(( ($(date +%s%N) - tb) / 1000000 ))"
    cat "$WORK/images.txt"
    GW_ELF="$WORK/apps/gateway/build/zephyr/zephyr.elf"
    RAIDER_ELF="$WORK/apps/raider/build/zephyr/zephyr.elf"
    ST_ELF="$WORK/boots/bootloader.elf"
    echo "--- ELF sizes"
    "$SIZE" "$ST_ELF" "$WORK/apps/app_a/build/zephyr/zephyr.elf" \
        "$WORK/apps/app_b/build/zephyr/zephyr.elf" \
        "$WORK/apps/app_bad_a/build/zephyr/zephyr.elf" "$GW_ELF" "$RAIDER_ELF"
else
    cp -r "$TRUSTED/common" "$WORK/apps/common"
    for app in gateway teststation; do
        cp -r "$TRUSTED/$app" "$WORK/apps/$app"
    done
    tb=$(date +%s%N); build gateway; echo "build_target gateway ms=$(( ($(date +%s%N) - tb) / 1000000 ))"
    tb=$(date +%s%N); build teststation; echo "build_target teststation ms=$(( ($(date +%s%N) - tb) / 1000000 ))"
    tb=$(date +%s%N); bash "$TOOLS/make_images.sh" "$WORK/images" >"$WORK/images.txt"; echo "build_target images ms=$(( ($(date +%s%N) - tb) / 1000000 ))"
    GW_ELF="$WORK/apps/gateway/build/zephyr/zephyr.elf"
    TS_ELF="$WORK/apps/teststation/build/zephyr/zephyr.elf"
    ST_ELF="$TS_ELF"
fi
t_build1=$(date +%s%N)
echo "build_ms=$(( (t_build1 - t_build0) / 1000000 ))"
SECONDS_RUN="${WINTER_SECONDS:-102}"

GEN_ARGS=(--gateway "$GW_ELF" --station "$ST_ELF" --images "$WORK/images"
    --seconds "$SECONDS_RUN" --out-dir "$WORK/run")
if [ "$STATION" = reference ]; then
    GEN_ARGS+=(--reference --raider "$RAIDER_ELF")
fi
if [ "${WINTER_HOOK_ONLY:-1}" = 1 ]; then
    GEN_ARGS+=(--hook-only)
else
    GEN_ARGS+=(--slice-ms "${WINTER_SLICE_MS:-1}")
fi
echo "cut_params A_PCT=${SP_CUT_A_PCT:-40} B_MS=${SP_CUT_B_MS:-0} C_MS=${SP_CUT_C_MS:-2}"
td=$(date +%s%N)
python3 "$TOOLS/gen_resc_run.py" "${GEN_ARGS[@]}" >/dev/null
echo "build_target driver ms=$(( ($(date +%s%N) - td) / 1000000 ))"

rc=0
t0=$(date +%s%N)
case "$MODE" in
    plain) renode_opts=(--plain); renode_hold=1 ;;
    hold) renode_opts=(); renode_hold=1 ;;
    eof) renode_opts=(); renode_hold=0 ;;
    *) echo "SP_RENODE_MODE must be plain, hold or eof (got '$MODE')" >&2; exit 2 ;;
esac
if [ "$renode_hold" = 1 ]; then
    timeout "$RENODE_TIMEOUT" /usr/bin/time -v -o "$WORK/run/time.txt" \
        renode --disable-xwt --console "${renode_opts[@]}" "$WORK/run/winter.resc" \
        < <(sleep 7200) >"$WORK/run/renode.out" 2>"$WORK/run/renode.err" || rc=$?
else
    timeout "$RENODE_TIMEOUT" /usr/bin/time -v -o "$WORK/run/time.txt" \
        renode --disable-xwt --console "${renode_opts[@]}" "$WORK/run/winter.resc" \
        </dev/null >"$WORK/run/renode.out" 2>"$WORK/run/renode.err" || rc=$?
fi
t1=$(date +%s%N)
wall_ms=$(( (t1 - t0) / 1000000 ))
mem=$(sed -n 's/^[[:space:]]*Maximum resident set size (kbytes): //p' "$WORK/run/time.txt" | head -1)
echo "wall_ms=$wall_ms peak_kib=${mem:-0}"
if [ "$rc" -ne 0 ]; then
    echo "renode exit $rc, last output:" >&2
    tail -n 20 "$WORK/run/renode.out" >&2
fi

echo "--- DRV"
cat "$WORK/run/driver.log"
echo "--- FLASH blocks: $(grep -c '^FLASH ' "$WORK/run/flash.txt" || true)"
echo "--- st-A GETs after cut"
python3 - "$WORK/run/driver.log" "$WORK/run/n3.log" <<'PY'
import re, sys
drv = open(sys.argv[1]).read().splitlines()
gw = open(sys.argv[2], errors="replace").read().splitlines()
cut_t = None
for line in drv:
    m = re.match(r"^DRV t=(\d+) CUT st=1\b", line)
    if m:
        cut_t = int(m.group(1)); break
offs = []
if cut_t is not None:
    for line in gw:
        m = re.match(r"^GW t=(\d+) rx GET st=1 .*\boff=(\d+)", line)
        if m and int(m.group(1)) > cut_t:
            offs.append((int(m.group(1)), int(m.group(2))))
for t, off in offs[:3]:
    print(f"st1_get_after_cut t={t} off={off}")
PY
echo "--- RAID"
grep -E 'trigger|rx RESULT|tx OFFER' "$WORK/run/n4.log" 2>/dev/null || true
echo "--- GW holds"
grep -E ' (STATUS_HOLD|STATUS_RESUME) ' "$WORK/run/n3.log" 2>/dev/null || true
if [ -s "$WORK/run/profile.txt" ]; then
    echo "--- PROFILE"
    cat "$WORK/run/profile.txt"
fi
echo "--- done"
status=0
if [ "$STATION" = reference ]; then
    mkdir -p "$WORK/out"
    set +e
    python3 "$TOOLS/check_skypatch.py" --gateway "$WORK/run/n3.log" \
        --driver "$WORK/run/driver.log" --flash-dir "$WORK/run/flash.txt" \
        --station "$WORK/run/n0.log" --station "$WORK/run/n1.log" --station "$WORK/run/n2.log" \
        --raider "$WORK/run/n4.log" \
        --virt-s "$SECONDS_RUN" --output "$WORK/out" > "$WORK/run/check.txt" 2> "$WORK/run/check.err"
    check_rc=$?
    set -e
    cat "$WORK/run/check.txt"
    if [ -s "$WORK/run/check.err" ]; then tail -n 5 "$WORK/run/check.err" >&2 || true; fi
    cut_count=$(grep -c '^DRV .* CUT ' "$WORK/run/driver.log" || true)
    flash_count=$(grep -c '^FLASH ' "$WORK/run/flash.txt" || true)
    printf 'cut_lines=%s flash_blocks=%s check_rc=%s\n' "$cut_count" "$flash_count" "$check_rc"
    for chk in all-updated resume-after-cut commit-cut trial-cut rollback forged-rejected downgrade-rejected truncated-rejected erase-discipline airtime no-halt; do
        if ! grep -q "^PASS $chk " "$WORK/run/check.txt"; then
            status=1
        fi
    done
    if [ "$check_rc" -ne 0 ]; then
        status=1
    fi
    if [ "$rc" -ne 0 ] || [ "$cut_count" -ne 3 ] || [ "$flash_count" -ne 12 ]; then
        status=1
    fi
else
    for i in 0 1 2 3; do
        grep -E " st=[1-3] done " "$WORK/run/n$i.log" 2>/dev/null || true
    done
    done_count=$(grep -hE " st=[1-3] done bytes=[0-9]+ sha=ok" "$WORK/run"/n[012].log 2>/dev/null | sed -n 's/.* st=\([1-3]\) done .*/\1/p' | sort -u | wc -l)
    cut_count=$(grep -c '^DRV .* CUT ' "$WORK/run/driver.log" || true)
    flash_count=$(grep -c '^FLASH ' "$WORK/run/flash.txt" || true)
    if [ "$rc" -ne 0 ] || [ "$done_count" -ne 3 ] || [ "$cut_count" -ne 3 ] || [ "$flash_count" -ne 12 ]; then
        status=1
    fi
fi
if [ "$status" -eq 0 ]; then
    echo "winter: PASS"
else
    echo "winter: FAIL"
fi
exit "$status"
