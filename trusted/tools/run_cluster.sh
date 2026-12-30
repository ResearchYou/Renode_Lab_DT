#!/bin/bash
# Inside the pod: build each firmware once, then fly each run.
#   run_cluster.sh "label:plan:limit_s:src:defs" ...
# plan: $WORK/plans/<plan>.txt; limit_s: wall seconds Renode may take (timeout by pid);
# src: "smoke" (trusted/smoke/smoke laid over firmware/src), "stub" (firmware/ as it is) or a
# directory $WORK/src/<src> whose sources are laid over the smoke ones;
# defs: -D macros joined by "+" (e.g. MP_LEVEL=2+raw_irq).
set -u
WORK=${MP_WORK:-/work/p}
OUT=/workspace/output
BUILD=/tmp/mp_build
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
    elif [ "$src" != stub ]; then
      cp "$WORK"/trusted/smoke/smoke/*.c "$tree/src/"
      if [ -d "$WORK/trusted/smoke/$src" ]; then
        cp "$WORK/trusted/smoke/$src"/*.c "$tree/src/"
      fi
    fi
    flags=""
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
  cp "$WORK/plans/$plan.txt" "$d/plan.txt"
  cp "$WORK/plans/$plan.json" "$d/plan.json"
  python3 -B "$WORK/trusted/tools/gen_resc.py" --elf "$dir/zephyr/zephyr.elf" --plan "$d/plan.txt" \
      --out "$d" || continue
  rc=0
  /usr/bin/time -o "$d/time.txt" -f "wall=%e user=%U sys=%S maxrss_kb=%M" \
      timeout "$limit" renode --disable-xwt --console --plain -e "include @$d/run.resc" \
      > "$d/renode.log" 2>&1 < /dev/null || rc=$?
  log="$d/panel.log"
  if [ -f "$log" ]; then
    echo "RENODE $label rc=$rc $(tail -1 "$d/time.txt") lines=$(wc -l < "$log") bytes=$(stat -c %s "$log") md5=$(md5sum < "$log" | cut -c1-12)"
    echo "  first='$(head -1 "$log")' last='$(tail -1 "$log")' stamp='$(grep STAMP "$log" | tail -1)'"
  else
    echo "RENODE $label rc=$rc $(tail -1 "$d/time.txt") NO_PANEL_LOG"
  fi
  grep -q PANEL_PLANT_FINISHED "$d/renode.log" || echo "NO_MARKER $label"
  grep -E -m8 'PANEL PLANT ERROR|\[ERROR\]|error CS|Exception' "$d/renode.log"
done
echo "END_POD"
