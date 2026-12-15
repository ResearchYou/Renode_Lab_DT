#!/usr/bin/env bash
# Keep a run short enough for the OOM limit: one probe group per build and run.
# The build cannot pass defines, so each step is a copy of main.c with another TEST_STEP.
#   probe/steps.sh            # inside the container, from /work/sky; writes /work/sky-b<N>/base
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${OUT:-/tmp/steps}"

for step in 5 6; do
    src="$OUT/src/step$step"
    rm -rf "$src" "$OUT/b$step"
    mkdir -p "$src"
    cp -r "$HERE/app" "$src/app"
    sed -i "s/^#define TEST_STEP 0u/#define TEST_STEP ${step}u/" "$src/app/src/main.c"
    grep -q "^#define TEST_STEP ${step}u" "$src/app/src/main.c" || { echo "step $step not set"; exit 1; }
    ( cd /opt/zephyrproject/zephyr && west build -p always -b stm32f4_disco -d "$OUT/b$step" "$src/app" ) \
        >"$OUT/build$step.log" 2>&1 || { echo "step $step build failed"; grep -E "error:" "$OUT/build$step.log" | head; exit 1; }
    echo "step $step built"
done