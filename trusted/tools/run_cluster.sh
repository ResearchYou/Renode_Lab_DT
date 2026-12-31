#!/bin/bash
# Inside the pod: build each firmware variant once, then fly each run.
#   run_cluster.sh "label:level:seed:limit_s:variant:defs" ...
# variant: "stub" (firmware/ as it is), "smoke" (trusted/smoke/smoke laid over firmware/src);
# defs: -D macros joined by "+" (SS_LEVEL=1/2 and the row switch names).
set -u
WORK=${SS_WORK:-/work}
OUT=/workspace/output
BUILD=/tmp/ss_build
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1
echo "NODE ${NODE_NAME:-$(hostname)} cpus=$(nproc) t=$(date +%T)"

for spec in "$@"; do
  IFS=: read -r label level seed limit variant defs <<< "$spec"
  key="${variant}_L${level}${defs//[^A-Za-z0-9]/_}"
  dir="$BUILD/$key"
  if [ ! -f "$dir/zephyr/zephyr.elf" ]; then
    tree="$BUILD/tree_$key"
    rm -rf "$tree"
    cp -r "$WORK/firmware" "$tree"
    if [ "$variant" = smoke ]; then
      cp "$WORK"/trusted/smoke/smoke/*.[ch] "$tree/src/"
    fi
    flags="-DSS_LEVEL=$level"
    for d in ${defs//+/ }; do flags="$flags -D$d"; done
    if ! west build -p always -b stm32f4_disco -d "$dir" "$tree" -- "-DEXTRA_CFLAGS=$flags" \
         > "$OUT/build_$key.log" 2>&1; then
      echo "BUILD_FAIL $key"
      grep -m20 -E 'error|Error' "$OUT/build_$key.log"
      continue
    fi
    echo "BUILD_OK $key warnings=$(grep -c 'warning:' "$OUT/build_$key.log")"
    grep -m5 'warning:' "$OUT/build_$key.log"
  fi
  d="$OUT/$label"
  mkdir -p "$d"
  cp "$WORK/plans/l${level}s${seed}.txt" "$d/plan.txt"
  python3 -B "$WORK/trusted/tools/gen_resc.py" --elf "$dir/zephyr/zephyr.elf" \
      --plan "$d/plan.txt" --out "$d" || continue
  rc=0
  /usr/bin/time -o "$d/time.txt" -f "wall=%e user=%U sys=%S maxrss_kb=%M" \
      timeout "$limit" renode --disable-xwt --console --plain -e "include @$d/run.resc" \
      > "$d/renode.log" 2>&1 < /dev/null || rc=$?
  echo "rc=$rc limit_s=$limit" > "$d/rc.txt"
  if [ -f "$d/stage.log" ]; then
    echo "RENODE $label rc=$rc $(tail -1 "$d/time.txt") lines=$(wc -l < "$d/stage.log") md5=$(md5sum < "$d/stage.log" | cut -c1-12)"
    echo "  first='$(head -1 "$d/stage.log")' last='$(tail -1 "$d/stage.log")'"
  else
    echo "RENODE $label rc=$rc $(tail -1 "$d/time.txt") NO_STAGE_LOG"
  fi
  grep -q STAGE_PLANT_END "$d/renode.log" || { echo "NO_MARKER $label"; tail -20 "$d/renode.log"; }
  grep -E -m8 'STAGE PLANT ERROR|\[ERROR\]|error CS|Exception' "$d/renode.log"
done
echo "END_POD t=$(date +%T)"
