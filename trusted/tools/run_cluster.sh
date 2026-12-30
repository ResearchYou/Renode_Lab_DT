#!/bin/bash
# Inside the pod: build each firmware variant once, then fly each run.
#   run_cluster.sh "label:seed:limit_s:variant:defs" ...
# variant: "stub" (firmware/ as it is) or "smoke" (trusted/smoke/smoke laid over firmware/src);
# defs: CL_ macros joined by "+" (CL_LEVEL=2 also picks the level 2 plan); limit_s: wall seconds
# Renode may take (timeout by pid).
set -u
WORK=${CL_WORK:-/work}
OUT=/workspace/output
BUILD=/tmp/cl_build
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1
echo "NODE ${NODE_NAME:-$(hostname)} cpus=$(nproc) t=$(date +%T)"

for spec in "$@"; do
  IFS=: read -r label seed limit variant defs <<< "$spec"
  key="$variant${defs//[^A-Za-z0-9]/_}"
  dir="$BUILD/$key"
  if [ ! -f "$dir/zephyr/zephyr.elf" ]; then
    tree="$BUILD/tree_$key"
    rm -rf "$tree"
    cp -r "$WORK/firmware" "$tree"
    [ "$variant" = smoke ] && cp "$WORK"/trusted/smoke/smoke/*.[ch] "$tree/src/"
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
  level=1
  [[ "+$defs+" == *+CL_LEVEL=2+* ]] && level=2
  cp "$WORK/plans/l${level}s$seed.txt" "$d/plan.txt"
  python3 -B "$WORK/trusted/tools/gen_resc.py" --elf "$dir/zephyr/zephyr.elf" \
      --plan "$d/plan.txt" --out "$d" || continue
  rc=0
  /usr/bin/time -o "$d/time.txt" -f "wall=%e user=%U sys=%S maxrss_kb=%M" \
      timeout "$limit" renode --disable-xwt --console --plain -e "include @$d/run.resc" \
      > "$d/renode.log" 2>&1 < /dev/null || rc=$?
  echo "rc=$rc limit_s=$limit" > "$d/rc.txt"
  rm -f "$d"/fill_*.bin
  if [ -f "$d/cargo.log" ]; then
    echo "RENODE $label rc=$rc $(tail -1 "$d/time.txt") lines=$(wc -l < "$d/cargo.log") md5=$(md5sum < "$d/cargo.log" | cut -c1-12)"
    echo "  first='$(head -1 "$d/cargo.log")' last='$(tail -1 "$d/cargo.log")'"
  else
    echo "RENODE $label rc=$rc $(tail -1 "$d/time.txt") NO_CARGO_LOG"
  fi
  grep -q CARGO_BENCH_END "$d/renode.log" || { echo "NO_MARKER $label"; tail -20 "$d/renode.log"; }
  grep -E -m8 'CARGO BENCH ERROR|\[ERROR\]|error CS|Exception' "$d/renode.log"
done
echo "END_POD t=$(date +%T)"
