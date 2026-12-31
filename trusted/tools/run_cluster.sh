#!/bin/bash
# Inside the pod: build each firmware variant once, then fly each run.
#   run_cluster.sh "label:level:seed:limit_s:variant:defs" ...
# variant: "stub" (firmware/ as it is), "smoke" (trusted/smoke/smoke laid over firmware/src),
# "ref1"/"ref2" (the reference of a level), "start1"/"start2" (the starter of a level: firmware/
# as it is, levels/2/firmware/src). Each lays its three files over firmware/src.
# defs: -D macros joined by "+" (SS_LEVEL=1/2 and the row switch names); smoke and stub only,
# the references and starters are built without -D, with -Wextra.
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
    flags="-DSS_LEVEL=$level"
    for d in ${defs//+/ }; do flags="$flags -D$d"; done
    case $variant in
      smoke) cp "$WORK"/trusted/smoke/smoke/*.[ch] "$tree/src/" ;;
      ref1|ref2) cp "$WORK/reference/firmware-l${variant#ref}"/src/*.[ch] "$tree/src/"; flags=-Wextra ;;
      start1) flags=-Wextra ;;
      start2) cp "$WORK"/levels/2/firmware/src/*.[ch] "$tree/src/"; flags=-Wextra ;;
    esac
    if ! west build -p always -b stm32f4_disco -d "$dir" "$tree" -- "-DEXTRA_CFLAGS=$flags" \
         > "$OUT/build_$key.log" 2>&1; then
      echo "BUILD_FAIL $key"
      grep -m20 -E 'error|Error' "$OUT/build_$key.log"
      continue
    fi
    echo "BUILD_OK $key warnings=$(grep -c 'warning:' "$OUT/build_$key.log")" \
      "in_participant_files=$(grep 'warning:' "$OUT/build_$key.log" | grep -cE '/(ss_pure|slidestage)\.[ch]:')"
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
