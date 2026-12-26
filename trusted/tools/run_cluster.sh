#!/bin/bash
# Build the TideMark smoke firmware for level 1 and level 2 once, then run the step-1 pod
# as two-run evaluations: every seed gets run A (a/, good PROM, 10 s L1 / 30 s L2) and run B
# (b/, one PROM CRC bit flipped, 2 s, no 0xFF window, no brown-out) in one pod:
#   bash trusted/tools/run_cluster.sh [main]
# Inside the lab container the tree is /work/p, outputs go to /workspace/output, builds to
# /tmp/tm_build.  Every Renode run is timed with /usr/bin/time -v.
set -u
MODE=${1:-main}
WORK=${TM_WORK:-/work/p}
OUT=${TM_OUT:-/workspace/output}
BUILD=${TM_BUILD:-/tmp/tm_build}
export PYTHONPATH=/opt/labkit:${PYTHONPATH:-}
rm -rf "$OUT"
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1

build() { # level
  local level=$1 dir="$BUILD/l$1" start=$SECONDS
  if ! west build -p always -b stm32f4_disco -d "$dir" "$WORK/trusted/smoke/fw" -- \
        -DTM_LEVEL="$level" -DEXTRA_DTC_OVERLAY_FILE="$WORK/trusted/smoke/fw/tm24.overlay" \
        > "$OUT/build_l$level.log" 2>&1; then
    echo "BUILD_FAIL level=$level"
    tail -80 "$OUT/build_l$level.log"
    exit 1
  fi
  echo "BUILD_OK level=$level seconds=$((SECONDS - start)) size=$(stat -c %s "$dir/zephyr/zephyr.elf")"
}

run_run() { # pair label run(a|b) level seed elf
  local pair=$1 run=$2 level=$3 seed=$4 elf=$5
  local out="$OUT/$pair/$run"
  mkdir -p "$out"
  if ! python3 "$WORK/trusted/tools/gen_resc.py" --seed "$seed" --level "$level" \
        --run "$run" --elf "$elf" --out "$out" > "$out/gen.log" 2>&1; then
    echo "GEN_FAIL label=$pair-$run"
    cat "$out/gen.log"
    return 1
  fi
  local rc=0
  /usr/bin/time -v -o "$out/time.txt" timeout 300 renode --disable-xwt --console \
      -e "include @$out/run.resc" > "$out/renode.log" 2>&1 < /dev/null || rc=$?
  local wall user sys rss
  wall=$(grep -F 'Elapsed (wall clock)' "$out/time.txt" 2>/dev/null | sed 's/.*: //')
  user=$(grep -F 'User time' "$out/time.txt" 2>/dev/null | awk '{print $NF}')
  sys=$(grep -F 'System time' "$out/time.txt" 2>/dev/null | awk '{print $NF}')
  rss=$(grep -F 'Maximum resident' "$out/time.txt" 2>/dev/null | awk '{print $NF}')
  echo "RENODE label=$pair-$run rc=$rc wall=${wall:-?} user=${user:-?} sys=${sys:-?} maxrss_kb=${rss:-?}"
  if [ -f "$out/tm24.log" ]; then
    python3 "$WORK/trusted/tools/oracle.py" --log "$out/tm24.log" --plan "$out/plan.txt" \
        > "$out/oracle.txt" 2>&1
    echo "ORACLE label=$pair-$run rc=$? $(head -1 "$out/oracle.txt")"
  else
    echo "NO_LOG label=$pair-$run"
  fi
  echo "== $pair-$run tm24 tail"
  tail -3 "$out/tm24.log" 2>/dev/null || true
  echo "== $pair-$run uart tail"
  tail -4 "$out/uart.log" 2>/dev/null || true
}

run_pair() { # label level seed elf
  local label=$1 level=$2 seed=$3 elf=$4
  run_run "$label" a "$level" "$seed" "$elf" || return 1
  run_run "$label" b "$level" "$seed" "$elf" || return 1
}

if [ "$MODE" = "main" ]; then
  build 1
  build 2
  for seed in 1 2 3; do
    run_pair "l1-s$seed" 1 "$seed" "$BUILD/l1/zephyr/zephyr.elf" || true
  done
  for seed in 1 2 3; do
    run_pair "l2-s$seed" 2 "$seed" "$BUILD/l2/zephyr/zephyr.elf" || true
  done
  run_pair "l2-s1-again" 2 1 "$BUILD/l2/zephyr/zephyr.elf" || true
  for run in a b; do
    for f in tm24.log uart.log; do
      if cmp -s "$OUT/l2-s1/$run/$f" "$OUT/l2-s1-again/$run/$f"; then
        echo "CMP $run/$f identical"
      else
        echo "CMP $run/$f DIFFER"
      fi
    done
  done
  echo "== measure summary"
  python3 "$WORK/trusted/tools/measure.py" "$OUT"
elif [ "$MODE" = "l2one" ]; then
  # One level 2 build and one level 2 seed 1 evaluation (runs A and B) alone: timing/RSS.
  build 2
  run_pair "l2-s1-alone" 2 1 "$BUILD/l2/zephyr/zephyr.elf"
else
  echo "unknown mode $MODE"
  exit 2
fi