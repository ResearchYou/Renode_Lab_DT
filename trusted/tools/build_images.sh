#!/usr/bin/env bash
# Image build only (docker/Dockerfile): everything of the lab that does not depend on the participant.
#   prebuilt/bootloader.elf, prebuilt/gateway.elf, prebuilt/raider.elf
#   prebuilt/station.tar: the station application, built three times with the starter's ota_agent.c.
#     grade.py unpacks it for the participant user behind the same path ($SP_STATION) and runs ninja,
#     which compiles the one file that changed and links again: about 2 s a build instead of 14 s.
#   keys/: the two signing keys of this image, drawn here and nowhere else.
set -euo pipefail
H="${1:?usage: build_images.sh HARNESS}"
W="${SP_STATION:?}"
GNU=/opt/zephyr-sdk/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi
P256=/opt/zephyrproject/modules/crypto/tf-psa-crypto/drivers/p256-m/p256-m
T=$(mktemp -d)
mkdir -p "$H/prebuilt" "$H/keys" "$W/lib" "$W/app/include"

for key in sign forged; do python3 "$H/tools/sign_image.py" --gen-key --key "$H/keys/$key.key.pem"; done
python3 "$H/tools/gen_pubkey.py" --pubkey "$H/keys/sign.key.pub.pem" --out "$T/bl_pubkey.h"

BL="$H/station/bootloader"
CFLAGS=(-mcpu=cortex-m4 -mthumb -mfloat-abi=soft -Os -ffreestanding -fno-builtin -ffunction-sections -fdata-sections
    -fno-unwind-tables -fno-exceptions -I"$T" -I"$BL" -I"$H/common" -I"$P256" -I"$BL/stubs" -DMBEDTLS_PSA_P256M_DRIVER_ENABLED)
for src in "$BL"/{boot_select,ota_verify,bl_hw,startup,boot_state}.c "$H"/common/sp_{image,sha256,journal,crc32,frame}.c; do
    "$GNU-gcc" "${CFLAGS[@]}" -Wall -Wextra -Werror -c "$src" -o "$T/$(basename "$src" .c).o"
done
"$GNU-gcc" "${CFLAGS[@]}" -w -c "$P256/p256-m.c" -o "$T/p256-m.o"
"$GNU-gcc" -mcpu=cortex-m4 -mthumb -mfloat-abi=soft -Os -nostdlib -Wl,--gc-sections -T "$BL/linker.ld" \
    "$T"/{boot_select,ota_verify,bl_hw,startup,boot_state,sp_image,sp_sha256,sp_journal,sp_crc32,p256-m}.o -lgcc \
    -o "$H/prebuilt/bootloader.elf"
# One object, always linked: a second definition of one of its functions in ota_agent.c is a link error, so the
# address the witness watches (ota_verify_mem) is that of the given code.
"$GNU-ld" -r -o "$W/lib/station.o" "$T"/{boot_state,ota_verify,sp_image,sp_sha256,sp_journal,sp_crc32,sp_frame,p256-m}.o

for node in gateway raider; do
    west build -p always -b stm32f4_disco -d "$T/$node" "$H/$node" -- -DUSER_CACHE_DIR="$T/zcache" >"$T/log" 2>&1 \
        || { tail -60 "$T/log"; exit 1; }
    python3 -P -m labkit.prebuilt save "$H/prebuilt" "$node" --elf "$T/$node/zephyr/zephyr.elf" \
        --source "$H/$node" --source "$H/common" --define BOARD=stm32f4_disco
done

cp -r "$H/station/app/." "$W/app/"
mv "$W"/app/src/*.h "$W/app/include/"
cp "$H"/common/*.h "$BL/boot_state.h" "$BL/ota_verify.h" "$W/app/include/"
cp /workspace/firmware/src/ota_agent.c "$W/app/src/"
for spec in "a 0 a" "b 1 b" "bad 0 a -DSP_APP_BAD=1"; do
    read -r name slot conf extra <<<"$spec"
    # shellcheck disable=SC2086
    west build -p always -b stm32f4_disco -d "$W/build_$name" "$W/app" -- -DSP_SLOT_ID="$slot" \
        -DEXTRA_CONF_FILE="$W/app/slot_$conf.conf" -DUSER_CACHE_DIR="$T/zcache" $extra >"$T/log" 2>&1 \
        || { tail -60 "$T/log"; exit 1; }
done
# posix format keeps the nanoseconds of the time stamps: ninja compares them.
tar --format=posix -C "$W" -cf "$H/prebuilt/station.tar" .
# What a participant may read: the given sources and headers. Not the journal, the verification or the bootloader.
mkdir -p /workspace/firmware/include /workspace/firmware/given
cp "$W"/app/include/*.h /workspace/firmware/include/
cp "$W"/app/src/{main,health,sensor,radio}.c /workspace/firmware/given/
rm -f /workspace/firmware/include/sp_plan_table.h
rm -rf "$W" "$T"
