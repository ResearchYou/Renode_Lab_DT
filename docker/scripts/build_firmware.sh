#!/bin/bash
set -euo pipefail

# Compile /workspace/firmware into /workspace/build.
#
# FIRMWARE_SRC (default /workspace/firmware) names the directory that holds main.c and
# CMakeLists.txt. A run mounts the repository checkout at /workspace/firmware, so the
# sources then live at $FIRMWARE_SRC/firmware.

FIRMWARE_SRC=${FIRMWARE_SRC:-/workspace/firmware}
BUILD_DIR=/workspace/build

if [ ! -f "$FIRMWARE_SRC/main.c" ] && [ -f "$FIRMWARE_SRC/firmware/main.c" ]; then
    FIRMWARE_SRC="$FIRMWARE_SRC/firmware"
fi
if [ ! -f "$FIRMWARE_SRC/CMakeLists.txt" ]; then
    echo "[ERROR] no CMakeLists.txt in $FIRMWARE_SRC" >&2
    exit 1
fi

echo "=== Building RP2040 sensor-filter firmware ==="

mkdir -p "$BUILD_DIR"
cd "$BUILD_DIR"

cmake "$FIRMWARE_SRC" \
    -DCMAKE_BUILD_TYPE=Release \
    -DPICO_BOARD=pico

make -j"$(nproc)" firmware

echo "=== Build complete ==="
ls -la "$BUILD_DIR/firmware.elf" "$BUILD_DIR/firmware.uf2" 2>/dev/null || true
