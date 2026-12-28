#!/bin/bash
# Inside the pod: build each firmware once, then fly each run.
#   run_cluster.sh "label:plan:limit_s:src:defs" ...
# plan: $WORK/plans/<plan>.txt; limit_s: wall seconds Renode may take (by pid);
# src: "smoke" (trusted/smoke/smoke/*.c laid over firmware/src), another directory name under
# trusted/smoke/, or "stub" for firmware as it is; defs: -D macros joined by "+" (may be empty).
set -u
WORK=${SC_WORK:-/work/p}
OUT=/workspace/output
BUILD=/tmp/sc_build
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1
echo "NODE ${NODE_NAME:-$(hostname)} $(uname -r) cpus=$(nproc)"

for spec in "$@"; do
  IFS=: read -r label plan limit src defs <<< "$spec"
  key="$src${defs//[^A-Za-z0-9]/_}"
  dir="$BUILD/$key"
  if [ ! -f "$dir/zephyr/zephyr.elf" ]; then
    tree="$BUILD/tree_$key"
    rm -rf "$tree"
    cp -r "$WORK/firmware" "$tree"
    if [ -d "$WORK/src/$src" ]; then
      cp "$WORK/src/$src"/*.c "$tree/src/"
    elif [ "$src" = smoke ]; then
      cp "$WORK"/trusted/smoke/smoke/*.c "$tree/src/"
    elif [ "$src" != stub ] && [ -d "$WORK/trusted/smoke/$src" ]; then
      cp "$WORK/trusted/smoke/$src"/*.c "$tree/src/"
    fi
    flags=""
    if [ -n "$defs" ]; then
      for d in ${defs//+/ }; do case "$d" in -D*) flags="$flags $d";; *) flags="$flags -D$d";; esac; done
    fi
    if ! west build -p always -b stm32f4_disco -d "$dir" "$tree" -- "-DEXTRA_CFLAGS=$flags" \
         > "$OUT/build_$key.log" 2>&1; then
      echo "BUILD_FAIL $key"
      grep -m20 -E 'error|Error' "$OUT/build_$key.log"
      continue
    fi
    echo "BUILD_OK $key warnings=$(grep -c 'warning:' "$OUT/build_$key.log")"
  fi
  d="$OUT/$label"
  mkdir -p "$d"
  cp "$WORK/plans/$plan.txt" "$d/plan.txt"
  python3 -B "$WORK/trusted/tools/gen_resc.py" --elf "$dir/zephyr/zephyr.elf" --plan "$d/plan.txt" \
      --out "$d" || continue
  rc=0
  /usr/bin/time -o "$d/time.txt" -f "wall=%e user=%U sys=%S maxrss_kb=%M" \
      timeout --foreground "$limit" renode --disable-xwt --console --plain \
      -e "include @$d/run.resc" > "$d/renode.log" 2>&1 < /dev/null || rc=$?
  log="$d/motor.log"
  lines=$(wc -l < "$log" 2>/dev/null || echo 0)
  bytes=$(stat -c %s "$log" 2>/dev/null || echo 0)
  echo "RENODE $label rc=$rc $(tail -1 "$d/time.txt" 2>/dev/null) lines=$lines bytes=$bytes md5=$(md5sum < "$log" 2>/dev/null | cut -c1-12)"
  echo "  first='$(head -1 "$log" 2>/dev/null)' last='$(tail -1 "$log" 2>/dev/null)'"
  grep -q MOTOR_PLANT_FINISHED "$d/renode.log" || echo "NO_MARKER $label"
  grep -q " INIT " "$log" 2>/dev/null || echo "NO_INIT $label"
  grep -E -m6 'MOTOR_PLANT ERROR|\[ERROR\]|error CS|Exception' "$d/renode.log" || true
done
echo "END_POD"