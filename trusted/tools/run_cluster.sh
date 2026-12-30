#!/bin/bash
# Inside the pod: build each firmware variant once, then fly each run. A variant that fails to
# build is reported and the next run goes on.
#   run_cluster.sh "label:plan:limit_s:variant:defs:watch" ...
# plan: $WORK/plans/<plan>.txt; limit_s: wall seconds Renode may take (timeout by pid);
# variant: "stub" (firmware/ as it is), "smoke" (trusted/smoke/smoke laid over firmware/src),
# "measure" (the same, with trusted/smoke/measure's supervisor.c in place of the smoke's),
# "ref1", "ref2" (the two files of reference/firmware-lN/src laid over firmware/src), "start1" or
# "start2" (the two starter files of level 1 and 2); the last four are built at their level
# (-DPS_LEVEL, as grade.py does it) with -Wall -Wextra;
# defs: -D macros joined by "+" (PS_LEVEL=2 for level 2); watch: 1 (watchpoints on) or 0.
set -u
WORK=${PS_WORK:-/work/p}
OUT=/workspace/output
BUILD=/tmp/ps_build
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1
echo "NODE ${NODE_NAME:-$(hostname)} cpus=$(nproc)"

for spec in "$@"; do
  IFS=: read -r label plan limit variant defs watch <<< "$spec"
  key="$variant${defs//[^A-Za-z0-9]/_}"
  dir="$BUILD/$key"
  if [ ! -f "$dir/zephyr/zephyr.elf" ]; then
    tree="$BUILD/tree_$key"
    rm -rf "$tree"
    cp -r "$WORK/firmware" "$tree"
    two=""
    case "$variant" in
      smoke|measure) cp "$WORK"/trusted/smoke/smoke/*.c "$tree/src/" ;;
      ref1|ref2) two="$WORK/reference/firmware-l${variant#ref}/src" ;;
      start1) two="$WORK/firmware/src" ;;
      start2) two="$WORK/levels/2/firmware/src" ;;
    esac
    [ -n "$two" ] && cp "$two/ps_pure.c" "$two/supervisor.c" "$tree/src/"
    [ "$variant" = measure ] && cp "$WORK"/trusted/smoke/measure/*.c "$tree/src/"
    flags=""
    case "$variant" in ref[12]|start[12]) flags="-DPS_LEVEL=${variant: -1} -Wall -Wextra" ;; esac
    for d in ${defs//+/ }; do flags="$flags -D$d"; done
    if ! west build -p always -b stm32f4_disco -d "$dir" "$tree" -- "-DEXTRA_CFLAGS=$flags" \
         > "$OUT/build_$key.log" 2>&1; then
      echo "BUILD_FAIL $key"
      grep -m20 -E 'error|Error' "$OUT/build_$key.log"
      continue
    fi
    echo "BUILD_OK $key warnings=$(grep -c 'warning:' "$OUT/build_$key.log")"
    grep -m5 'warning:' "$OUT/build_$key.log"
    cp "$dir/zephyr/zephyr.map" "$OUT/map_$key.map"
  fi
  d="$OUT/$label"
  mkdir -p "$d"
  cp "$WORK/plans/$plan.txt" "$d/plan.txt"
  cp "$WORK/plans/$plan.json" "$d/plan.json"
  nowatch=""
  [ "${watch:-1}" = 0 ] && nowatch=--no-watch
  python3 -B "$WORK/trusted/tools/gen_resc.py" --elf "$dir/zephyr/zephyr.elf" --plan "$d/plan.txt" \
      --out "$d" $nowatch || continue
  rc=0
  /usr/bin/time -o "$d/time.txt" -f "wall=%e user=%U sys=%S maxrss_kb=%M" \
      timeout "$limit" renode --disable-xwt --console --plain -e "include @$d/run.resc" \
      > "$d/renode.log" 2>&1 < /dev/null || rc=$?
  echo "rc=$rc limit_s=$limit" > "$d/rc.txt"
  if [ -f "$d/bench.log" ]; then
    echo "RENODE $label rc=$rc $(tail -1 "$d/time.txt") lines=$(wc -l < "$d/bench.log") md5=$(md5sum < "$d/bench.log" | cut -c1-12)"
    echo "  first='$(head -1 "$d/bench.log")' last='$(tail -1 "$d/bench.log")'"
  else
    echo "RENODE $label rc=$rc $(tail -1 "$d/time.txt") NO_BENCH_LOG"
  fi
  grep -q PARTI_BENCH_FINISHED "$d/renode.log" || { echo "NO_MARKER $label"; tail -20 "$d/renode.log"; }
  grep -E -m8 'PARTI BENCH ERROR|\[ERROR\]|error CS|Exception' "$d/renode.log"
done
echo "END_POD"
