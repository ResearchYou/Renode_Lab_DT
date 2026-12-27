#!/bin/bash
# One pod: build the ELFs the runs need, then fly each run.
#   run_cluster.sh "label,build,seed,level,seconds,logging,iters[,gen_plan options]" ...
# (options joined by "+", for example --commands+200)
# build: rel | abs | alone (trusted/smoke/fw) or a probe variant of trusted/smoke/probes;
# level 0 = the probe plan (its "seconds" field is the stuck job's budget in steps, 0 = 65). hub/cage.py (put there by stage.sh) is the hub's cage.py.
set -u
WORK=${TC_WORK:-/work/p}
OUT=/workspace/output
BUILD=/tmp/tc_build
export TC_HUB="$WORK/hub"
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1

build() { # name iters
  local name=$1 iters=$2 dir="$BUILD/$1_$2" src start=$SECONDS extra=""
  case "$name" in
    rel) src=fw; extra="" ;;
    abs) src=fw; extra="-DSMOKE_ABS=1 -DSMOKE_MARKS=1" ;;
    alone) src=fw; extra="-DSMOKE_ABS=1 -DSMOKE_ALONE=1" ;;
    *) src=probes; extra="-DPROBE=$name" ;;
  esac
  [ -f "$dir/zephyr/zephyr.elf" ] && return 0
  if ! west build -p always -b stm32f4_disco -d "$dir" "$WORK/trusted/smoke/$src" -- \
        -DCAGE_STEP_ITERS="$iters" $extra > "$OUT/build_${name}_$iters.log" 2>&1; then
    echo "BUILD_FAIL $name iters=$iters"
    grep -m20 -E 'error|Error' "$OUT/build_${name}_$iters.log"
    return 1
  fi
  echo "BUILD_OK $name iters=$iters seconds=$((SECONDS - start)) warnings=$(grep -c 'warning:' "$OUT/build_${name}_$iters.log")"
  grep -m5 'warning:' "$OUT/build_${name}_$iters.log"
  return 0
}

for spec in "$@"; do
  IFS=, read -r label bld seed level seconds logging iters extra <<< "$spec"
  build "$bld" "$iters" || continue
  d="$OUT/$label"
  mkdir -p "$d"
  if [ "$level" = 0 ]; then
    python3 "$WORK/trusted/tools/gen_plan.py" --probe --seed "$seed" --iters "$iters" \
        --trace 40 --budget "$seconds" --out "$d/plan.txt" || continue
  else
    python3 "$WORK/trusted/tools/gen_plan.py" --seed "$seed" --level "$level" --iters "$iters" \
        --seconds "$seconds" --trace 40 --marks ${extra//+/ } --out "$d/plan.txt" || continue
  fi
  nolog=""
  [ "$logging" = 0 ] && nolog=--no-logging
  python3 "$WORK/trusted/tools/gen_resc.py" --elf "$BUILD/${bld}_$iters/zephyr/zephyr.elf" \
      --plan "$d/plan.txt" --out "$d" $nolog || continue
  rc=0
  timeout 900 /usr/bin/time -v -o "$d/time.txt" renode --disable-xwt --console --plain \
      -e "include @$d/run.resc" > "$d/renode.log" 2>&1 < /dev/null || rc=$?
  wall=$(grep -E 'Elapsed \(wall clock\)' "$d/time.txt" | sed 's/.*: //')
  rss=$(grep -F 'Maximum resident' "$d/time.txt" | awk '{print $NF}')
  first=$(head -1 "$d/oven.log" 2>/dev/null)
  echo "RENODE $label rc=$rc wall=$wall maxrss_kb=$rss first='$first' last='$(tail -1 "$d/oven.log" 2>/dev/null)'"
  grep -E -m8 'TC PLAN ERROR|\[ERROR\]|error CS|Error' "$d/renode.log"
  grep -E -m12 'FAULT|ASSERT|fault|PROBE' "$d/console.log" 2>/dev/null
  if [ -f "$d/oven.log" ] && [ -f "$d/stats.txt" ]; then
    abs=""
    [ "$bld" = abs ] || [ "$bld" = alone ] && abs=--absolute
    if [ "$level" != 0 ]; then
      python3 "$WORK/trusted/tools/measure.py" "$d" --plan "$d/plan.txt" $abs --cage "$TC_HUB"
    else
      python3 "$WORK/trusted/tools/cuts.py" "$d" --plan "$d/plan.txt"
    fi
  fi
done
echo "END_POD"
