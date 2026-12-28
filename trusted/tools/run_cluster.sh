#!/bin/bash
# Inside the pod: build each firmware once, then fly each run.
#   run_cluster.sh "label,plan,limit_s,defs,conf[,src]" ...
# plan: a file of $WORK/plans without .txt; limit_s: wall seconds Renode may take (timeout by
# pid); defs: -D macros of trusted/smoke/smoke/watch.c joined by "+" (may be empty); conf: files
# of trusted/smoke/conf joined by "+" (may be empty); src: a directory of *.c laid over
# firmware/src (default: the smoke firmware's watch.c and watch_pure.c).
set -u
WORK=${SW_WORK:-/work/p}
OUT=/workspace/output
BUILD=/tmp/sw_build
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1
echo "NODE ${NODE_NAME:-$(hostname)} $(uname -r) cpus=$(nproc)"

for spec in "$@"; do
  IFS=, read -r label plan limit defs conf src <<< "$spec"
  src=${src:-trusted/smoke/smoke}
  key="k_${plan%%_*}_${defs//[^A-Za-z0-9]/_}_${conf//[^A-Za-z0-9]/_}_${src//[^A-Za-z0-9]/_}"
  dir="$BUILD/$key"
  if [ ! -f "$dir/zephyr/zephyr.elf" ]; then
    tree="$BUILD/tree_$key"
    cp -r "$WORK/firmware" "$tree"
    cp "$WORK/$src"/*.c "$tree/src/"
    flags=""
    for d in ${defs//+/ }; do flags="$flags -D$d"; done
    extra=""
    for c in ${conf//+/ }; do extra="$extra${extra:+;}$WORK/trusted/smoke/conf/$c.conf"; done
    # level 1 runs are built as the image builds level 1: no job hooks
    hooks=1
    case $plan in l1_*) hooks=0 ;; esac
    if ! west build -p always -b stm32f4_disco -d "$dir" "$tree" -- -DSW_JOB_HOOKS=$hooks \
         -DEXTRA_CFLAGS="$flags" ${extra:+"-DEXTRA_CONF_FILE=$extra"} > "$OUT/build_$key.log" 2>&1; then
      echo "BUILD_FAIL $key"
      grep -m20 -E 'error|Error' "$OUT/build_$key.log"
      continue
    fi
    echo "BUILD_OK $key warnings=$(grep -c 'warning:' "$OUT/build_$key.log")"
    grep -m5 'warning:' "$OUT/build_$key.log"
    grep -E '^(# )?CONFIG_(MPU_STACK_GUARD|STACK_SENTINEL|HW_STACK_PROTECTION|REBOOT|TIMESLICING|TIMESLICE_SIZE|NUM_PREEMPT_PRIORITIES)[ =]' "$dir/zephyr/.config"
    "$(find /opt -name arm-zephyr-eabi-objdump | head -1)" -d "$dir/zephyr/zephyr.elf" \
      | awk '/<(sw_panic_here|sw_panic_call|sw_call_site|sw_fault_isr|sw_udf0|sw_deep)>:/{f=1} /^$/{f=0} f' > "$OUT/sites_$key.txt"
  fi
  d="$OUT/$label"
  mkdir -p "$d"
  cp "$WORK/plans/$plan.txt" "$d/plan.txt"
  python3 "$WORK/trusted/tools/gen_resc.py" --elf "$dir/zephyr/zephyr.elf" --plan "$d/plan.txt" \
      --out "$d" || continue
  rc=0
  timeout "$limit" /usr/bin/time -v -o "$d/time.txt" renode --disable-xwt --console --plain \
      -e "include @$d/run.resc" > "$d/renode.log" 2>&1 < /dev/null || rc=$?
  rm -f "$d"/fill*.bin
  wall=$(grep -E 'Elapsed \(wall clock\)' "$d/time.txt" | sed 's/.*: //')
  user=$(grep -F 'User time' "$d/time.txt" | awk '{print $NF}')
  sys=$(grep -F 'System time' "$d/time.txt" | awk '{print $NF}')
  rss=$(grep -F 'Maximum resident' "$d/time.txt" | awk '{print $NF}')
  echo "RENODE $label rc=$rc wall=$wall user=$user sys=$sys maxrss_kb=$rss lines=$(wc -l < "$d/bench.log") bytes=$(stat -c %s "$d/bench.log") dumps=$(wc -l < "$d/store.txt")"
  echo "  first='$(head -1 "$d/bench.log")' last='$(tail -1 "$d/bench.log")'"
  grep -E -m1 'PUMP_BENCH_FINISHED' "$d/renode.log" || echo "NO_MARKER $label"
  grep -E -m8 'PUMP PLAN ERROR|\[ERROR\]|error CS|Exception' "$d/renode.log"
done
echo "END_POD"
