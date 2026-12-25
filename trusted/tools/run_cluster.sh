#!/bin/bash
# Build the three Zephyr applications for one seed/level, generate the Renode script and run it.
#   bash trusted/tools/run_cluster.sh SEED LEVEL [OBC_APP_DIR]
# OBC_APP_DIR is the computer's application (default: the scripted smoke OBC), e.g. reference/firmware.
# Runs inside the lab container with the tree at /work; logs and run.json go to /tmp/cs_out.
set -u
SEED=${1:?usage: run_cluster.sh SEED LEVEL [OBC_APP_DIR]}
LEVEL=${2:-1}
OBC_APP=${3:-trusted/smoke/obc}
WORK=${WORK:-/work}
OUT=${CS_OUT:-/tmp/cs_out}
BUILD=${CS_BUILD:-/tmp/cs_build}
export PYTHONPATH=/opt/labkit:${PYTHONPATH:-}
rm -rf "$OUT" "$BUILD"
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1

if ! python3 trusted/tools/gen_resc.py --seed "$SEED" --level "$LEVEL" --out "$OUT" --headers-only \
        > "$OUT/headers.log" 2>&1; then
  cat "$OUT/headers.log"; exit 1
fi
for app in bus radio; do
  if ! west build -p always -b stm32f4_disco -d "$BUILD/$app" "trusted/node/$app" \
        -- -DCS_PLAN_DIR="$OUT/plan/$app" > "$OUT/build_$app.log" 2>&1; then
    echo "BUILD_FAIL $app"; tail -60 "$OUT/build_$app.log"; exit 1
  fi
done
if ! west build -p always -b stm32f4_disco -d "$BUILD/obc" "$OBC_APP" \
      -- -DCS_PLAN_DIR="$OUT/plan/obc" > "$OUT/build_obc.log" 2>&1; then
  echo "BUILD_FAIL obc"; tail -60 "$OUT/build_obc.log"; exit 1
fi
echo "BUILD_OK"
if ! python3 trusted/tools/gen_resc.py --seed "$SEED" --level "$LEVEL" --out "$OUT" \
      --obc-elf "$BUILD/obc/zephyr/zephyr.elf" \
      --bus-elf "$BUILD/bus/zephyr/zephyr.elf" \
      --radio-elf "$BUILD/radio/zephyr/zephyr.elf" > "$OUT/gen.log" 2>&1; then
  echo "GEN_FAIL"; cat "$OUT/gen.log"; exit 1
fi
echo "GEN_OK"

rc=0
python3 -P -m labkit.resc run "$OUT/run.resc" "$OUT/renode.log" --timeout 420 \
  --out "$OUT/run.json" || rc=$?
echo "RENODE_RC=$rc"
if [ -f "$OUT/run.json" ]; then cat "$OUT/run.json"; echo; fi
if [ -f "$OUT/renode.log" ]; then
  echo "== renode log tail"
  tail -15 "$OUT/renode.log"
fi
for n in bus radio obc; do
  echo "== $n.log tail"
  tail -4 "$OUT/$n.log" 2>/dev/null || true
done
[ -f "$OUT/driver.log" ] && { echo "== driver.log"; cat "$OUT/driver.log"; }
exit "$rc"
