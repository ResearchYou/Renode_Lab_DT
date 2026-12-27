#!/bin/bash
# One pod: build the ELFs the runs need, then fly each run.
#   run_cluster.sh "label,build,seed,level,seconds,logging,iters[,gen_plan options]" ...
# (options joined by "+", for example --commands+200)
# build: rel | abs | alone (trusted/smoke/fw), a probe variant of trusted/smoke/probes, or a tree
# of reference/: l1 | l2 | l3, with "l3:c1" the alternative scheduler alternatives-l3/sched_c1.c,
# "l2:no_budget_enforcement" that patch of trusted/mutations/l2, "l3:counted" level 2's sched.c at
# level 3, "l3:handler" the mutant statistics_read_in_a_handler (statistics read in a timer
# handler), "l3:tick_charge" the fault
# tick_charge_plus_one_tick, "l1:idle" the harness alone; these are judged by validate.py. Every build is made on
# the kernel with the two patches of trusted/kernel (usage_isr_trap, thread_create_isr_trap); the
# suffix "nokernelpatch" ("l3:nokernelpatch") builds on the unpatched one, for comparison only. The one-word spec
# "suite" runs the host suite. level 0 = the probe plan (its "seconds" field is the stuck job's
# budget in steps, 0 = 65).
set -u
WORK=${TC_WORK:-/work/p}
OUT=/workspace/output
BUILD=/tmp/tc_build
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1

build() { # name iters
  local name=$1 iters=$2
  local dir="$BUILD/${1/:/_}_$2" src start=$SECONDS extra="" trap=1
  case "$name" in *:nokernelpatch) trap="" ;; esac
  case "$name" in
    rel) src=fw; extra="" ;;
    abs) src=fw; extra="-DSMOKE_ABS=1 -DSMOKE_MARKS=1" ;;
    alone) src=fw; extra="-DSMOKE_ABS=1 -DSMOKE_ALONE=1" ;;
    l[123]|l[123]:*) src=ref; extra="" ;;
    *) src=probes; extra="-DPROBE=$name" ;;
  esac
  [ -f "$dir/zephyr/zephyr.elf" ] && return 0
  local tree="$WORK/trusted/smoke/$src"
  if [ "$src" = ref ]; then
    local level=${name%%:*} fault=""
    case "$name" in *:*) fault=${name#*:} ;; esac
    [ "$fault" = nokernelpatch ] && fault=""
    tree="$BUILD/tree_${name/:/_}"
    rm -rf "$tree"
    cp -r "$WORK/reference/firmware-$level" "$tree"
    case "$fault" in
      "") ;;
      b0|c1|c2) cp "$WORK/reference/alternatives-l3/sched_$fault.c" "$tree/src/sched.c" ;;
      counted) cp "$WORK/reference/firmware-l2/src/sched.c" "$tree/src/sched.c" ;;
      diag|diag_timing) rm -rf "$tree"; cp -r "$WORK/trusted/smoke/tc06" "$tree"
        [ "$fault" = diag_timing ] && echo CONFIG_THREAD_RUNTIME_STATS_USE_TIMING_FUNCTIONS=y >> "$tree/prj.conf" ;;
      handler) git -C "$tree" apply "$WORK/trusted/mutations/l3/statistics_read_in_a_handler.patch" ;;
      tick_charge) git -C "$tree" apply "$WORK/trusted/mutations/l3/tick_charge_plus_one_tick.patch" ;;
      idle) cp "$WORK/trusted/smoke/idle_sched.c" "$tree/src/sched.c" ;;
      *) git -C "$tree" apply "$WORK/trusted/mutations/l${level#l}/$fault.patch" || { echo "BUILD_FAIL $name patch"; return 1; } ;;
    esac
  fi
  # the kernel traps (trusted/kernel) are patched into Zephyr for this build only
  local patches=("$WORK/trusted/kernel/usage_isr_trap.patch" "$WORK/trusted/kernel/thread_create_isr_trap.patch") built=0
  if [ -n "$trap" ]; then
    git -C "$ZEPHYR_BASE" apply "${patches[@]}" || { echo "BUILD_FAIL $name kernel patch"; return 1; }
  fi
  west build -p always -b stm32f4_disco -d "$dir" "$tree" -- \
        -DCAGE_STEP_ITERS="$iters" $extra > "$OUT/build_${name/:/_}_$iters.log" 2>&1 || built=$?
  if [ -n "$trap" ]; then
    git -C "$ZEPHYR_BASE" apply -R "${patches[@]}" || { echo "KERNEL_NOT_RESTORED"; exit 1; }
  fi
  if [ "$built" != 0 ]; then
    echo "BUILD_FAIL $name iters=$iters"
    grep -m20 -E 'error|Error' "$OUT/build_${name/:/_}_$iters.log"
    return 1
  fi
  echo "BUILD_OK $name iters=$iters seconds=$((SECONDS - start)) warnings=$(grep -c 'warning:' "$OUT/build_${name/:/_}_$iters.log")"
  grep -m5 'warning:' "$OUT/build_${name/:/_}_$iters.log"
  return 0
}

for spec in "$@"; do
  if [ "$spec" = suite ]; then
    for l in 1 2 3; do python3 "$WORK/trusted/native/suite.py" --level $l; echo "SUITE level=$l rc=$?"; done
    continue
  fi
  IFS=, read -r label bld seed level seconds logging iters extra <<< "$spec"
  ref=""
  case "$bld" in l[123]|l[123]:*) ref=1 ;; esac
  build "$bld" "$iters" || continue
  d="$OUT/$label"
  mkdir -p "$d"
  if [ "$level" = 0 ]; then
    python3 "$WORK/trusted/tools/gen_plan.py" --probe --seed "$seed" --iters "$iters" \
        --trace 40 --budget "$seconds" --out "$d/plan.txt" || continue
  else
    marks=--marks
    [ -n "$ref" ] && marks=""
    if [ -f "$WORK/plans/$label.txt" ]; then        # a plan flown before, instead of today's draw
      cp "$WORK/plans/$label.txt" "$d/plan.txt"
    else
      python3 "$WORK/trusted/tools/gen_plan.py" --seed "$seed" --level "$level" --iters "$iters" \
          --seconds "$seconds" --trace 40 $marks ${extra//+/ } --out "$d/plan.txt" || continue
    fi
  fi
  nolog=""
  [ "$logging" = 0 ] && nolog=--no-logging
  python3 "$WORK/trusted/tools/gen_resc.py" --elf "$BUILD/${bld/:/_}_$iters/zephyr/zephyr.elf" \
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
      [ -n "$ref" ] && abs=--absolute
      python3 "$WORK/trusted/tools/measure.py" "$d" --plan "$d/plan.txt" $abs
    else
      python3 "$WORK/trusted/tools/cuts.py" "$d" --plan "$d/plan.txt"
    fi
  fi
  if [ -n "$ref" ]; then
    python3 "$WORK/trusted/tools/validate.py" "$d/oven.log" "$d/plan.txt" --out "$d/result.json" | sed "s/^/V $label /"
  else
    grep -m4 ' SPIN ' "$d/oven.log" 2>/dev/null
  fi
done
echo "END_POD"
