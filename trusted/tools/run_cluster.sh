#!/bin/bash
# Inside the pod: build each firmware variant once, then fly each run.
#   run_cluster.sh "label:level:seed:limit_s:variant:defs" ...
# variant: "stub" or "start1" (firmware/ as it is), "smoke" (trusted/smoke/smoke laid over
# firmware/src), "ref1", "ref2", "start2" (the three files of a reference or of the level 2
# starter laid over firmware/src; built with -Wextra).
# defs: -D macros joined by "+" (RL_LEVEL is added).  A run without a MODEL line failed.
set -u
WORK=${RL_WORK:-/work}
OUT=/workspace/output
BUILD=/tmp/rl_build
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
    flags="-DRL_LEVEL=$level"
    for d in ${defs//+/ }; do flags="$flags -D$d"; done
    case "$variant" in
      stub) ;;
      smoke) cp "$WORK"/trusted/smoke/smoke/*.c "$tree/src/" ;;
      ref1) cp "$WORK"/reference/firmware-l1/src/* "$tree/src/"; flags="$flags -Wextra" ;;
      ref2) cp "$WORK"/reference/firmware-l2/src/* "$tree/src/"; flags="$flags -Wextra" ;;
      start1) flags="$flags -Wextra" ;;
      start2) cp "$WORK"/levels/2/firmware/src/* "$tree/src/"; flags="$flags -Wextra" ;;
      *) echo "BUILD_FAIL $key: unknown variant $variant"; continue ;;
    esac
    if ! west build -p always -b stm32f4_disco -d "$dir" "$tree" -- "-DEXTRA_CFLAGS=$flags" \
         > "$OUT/build_$key.log" 2>&1; then
      echo "BUILD_FAIL $key"
      grep -m20 -E 'error|Error' "$OUT/build_$key.log"
      continue
    fi
    mine='/src/(rl_pure\.[ch]|raillock\.c):[0-9:]* warning:'
    echo "BUILD_OK $key warnings=$(grep -c 'warning:' "$OUT/build_$key.log")" \
         "participant_warnings=$(grep -cE "$mine" "$OUT/build_$key.log")"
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
  if [ -f "$d/rail.log" ] && head -1 "$d/rail.log" | grep -q ' MODEL '; then
    echo "RENODE $label rc=$rc $(tail -1 "$d/time.txt") lines=$(wc -l < "$d/rail.log") md5=$(md5sum < "$d/rail.log" | cut -c1-12)"
    echo "  last='$(tail -1 "$d/rail.log")' $(grep -h SCANSTAT "$d/renode.log")"
    python3 -B "$WORK/trusted/tools/judge.py" "$d/rail.log" --plan "$d/plan.txt" --brief
  else
    echo "RENODE $label rc=$rc $(tail -1 "$d/time.txt") NO_MODEL_LINE"
  fi
  grep -q RAIL_PLANT_END "$d/renode.log" || { echo "NO_END $label"; tail -20 "$d/renode.log"; }
  grep -E -m8 'RAIL PLANT ERROR|\[ERROR\]|error CS|Exception' "$d/renode.log"
done
echo "END_POD t=$(date +%T)"
