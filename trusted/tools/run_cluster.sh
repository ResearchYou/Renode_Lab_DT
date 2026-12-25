#!/bin/bash
# Build the three Zephyr applications once, then run one Renode flight per seed.
#   bash trusted/tools/run_cluster.sh "SEED..." LEVEL [OBC_APP_DIR]
# OBC_APP_DIR is the computer's application (default: the scripted smoke OBC), e.g. reference/level2.
# Runs inside the lab container with the tree at /work. Logs and run.json go to CS_OUT
# (/tmp/cs_out), with more than one seed to CS_OUT/s<seed>. An ELF already in CS_BUILD is used again:
# bus, radio and every computer but the smoke OBC are the same for every seed.
set -u
SEEDS=${1:?usage: run_cluster.sh "SEED..." LEVEL [OBC_APP_DIR]}
LEVEL=${2:-1}
OBC_APP=${3:-trusted/smoke/obc}
WORK=${WORK:-/work}
OUT=${CS_OUT:-/tmp/cs_out}
BUILD=${CS_BUILD:-/tmp/cs_build}
export PYTHONPATH=/opt/labkit:${PYTHONPATH:-}
rm -rf "$OUT"
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1

build() { # directory under BUILD, application, cmake arguments
  local dir="$BUILD/$1" app=$2 start=$SECONDS
  shift 2
  if ! west build -p always -b stm32f4_disco -d "$dir" "$app" -- "$@" > "$OUT/build_$(basename "$dir").log" 2>&1; then
    echo "BUILD_FAIL $app"; tail -60 "$OUT/build_$(basename "$dir").log"; exit 1
  fi
  echo "BUILD_OK $app seconds=$((SECONDS - start))"
}

for node in bus radio; do
  [ -f "$BUILD/$node/zephyr/zephyr.elf" ] || build "$node" "trusted/node/$node"
done
obc="obc-$(basename "$OBC_APP")"

rc=0
for seed in $SEEDS; do
  out=$OUT
  [ "$SEEDS" = "$seed" ] || out="$OUT/s$seed"
  mkdir -p "$out"
  if ! python3 trusted/tools/gen_resc.py --seed "$seed" --level "$LEVEL" --out "$out" --headers-only \
          > "$out/headers.log" 2>&1; then
    cat "$out/headers.log"; exit 1
  fi
  if [ "$OBC_APP" = trusted/smoke/obc ]; then
    build "$obc" "$OBC_APP" -DCS_PLAN_DIR="$out/plan/obc"      # its schedule is compiled in
  elif [ ! -f "$BUILD/$obc/zephyr/zephyr.elf" ]; then
    build "$obc" "$OBC_APP"
  fi
  sha256sum "$BUILD/bus/zephyr/zephyr.elf" "$BUILD/radio/zephyr/zephyr.elf" \
    "$BUILD/$obc/zephyr/zephyr.elf" | tee "$out/elf.sha256"
  if ! python3 trusted/tools/gen_resc.py --seed "$seed" --level "$LEVEL" --out "$out" \
        --obc-elf "$BUILD/$obc/zephyr/zephyr.elf" \
        --bus-elf "$BUILD/bus/zephyr/zephyr.elf" \
        --radio-elf "$BUILD/radio/zephyr/zephyr.elf" > "$out/gen.log" 2>&1; then
    echo "GEN_FAIL"; cat "$out/gen.log"; exit 1
  fi
  run=0
  python3 -P -m labkit.resc run "$out/run.resc" "$out/renode.log" --timeout 420 \
    --out "$out/run.json" || run=$?
  [ "$run" -eq 0 ] || rc=$run
  echo "RENODE_RC=$run seed=$seed"
  if [ -f "$out/run.json" ]; then cat "$out/run.json"; echo; fi
  [ -f "$out/renode.log" ] && { echo "== renode log tail"; tail -15 "$out/renode.log"; }
  for n in bus radio obc; do
    echo "== $n.log tail"
    tail -4 "$out/$n.log" 2>/dev/null || true
  done
  [ -f "$out/driver.log" ] && { echo "== driver.log"; cat "$out/driver.log"; }
  echo "== check_run seed=$seed"
  python3 trusted/tools/check_run.py "$out" | tee "$out/check.txt"
done
exit "$rc"
