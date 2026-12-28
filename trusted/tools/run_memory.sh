#!/bin/bash
# Inside the 6 GiB pod: sample Renode's resident memory (by pid, /proc) every 5 s against
# virtual time for each row.   run_memory.sh "label:plan:limit_s:src:defs" ...
set -u
WORK=${SC_WORK:-/work/p}
OUT=/workspace/output
BUILD=/tmp/sc_mem_build
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1
echo "NODE ${NODE_NAME:-$(hostname)} cpus=$(nproc)"

for spec in "$@"; do
  IFS=: read -r label plan limit src defs <<< "$spec"
  key="$src${defs//[^A-Za-z0-9]/_}"
  dir="$BUILD/$key"
  if [ ! -f "$dir/zephyr/zephyr.elf" ]; then
    tree="$BUILD/tree_$key"
    rm -rf "$tree"
    cp -r "$WORK/firmware" "$tree"
    if [ "$src" = smoke ]; then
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
    echo "BUILD_OK $key"
  fi
  d="$OUT/$label"
  mkdir -p "$d"
  cp "$WORK/plans/$plan.txt" "$d/plan.txt"
  python3 -B "$WORK/trusted/tools/gen_resc.py" --elf "$dir/zephyr/zephyr.elf" --plan "$d/plan.txt" \
      --out "$d" || continue
  start=$(date +%s)
  renode --disable-xwt --console --plain -e "include @$d/run.resc" \
      > "$d/renode.log" 2>&1 < /dev/null &
  pid=$!
  : > "$d/mem.tsv"
  killed=0
  last_stamp=0
  while kill -0 "$pid" 2>/dev/null; do
    now=$(date +%s)
    el=$((now - start))
    rss=$(awk '/VmRSS/{print $2}' "/proc/$pid/status" 2>/dev/null || echo 0)
    ut=$(awk '{print $14+$15}' "/proc/$pid/stat" 2>/dev/null || echo 0)
    st=$(grep -a STAMP "$d/motor.log" 2>/dev/null | tail -1 | awk '{print $1}' || true)
    [ -n "${st:-}" ] && last_stamp=$st
    printf '%s %s %s %s %s\n' "$el" "${rss:-0}" "${ut:-0}" "$last_stamp" "$(stat -c %s "$d/motor.log" 2>/dev/null || echo 0)" >> "$d/mem.tsv"
    if [ "$el" -ge "$limit" ]; then
      killed=1
      kill -TERM "$pid" 2>/dev/null
      sleep 1
      kill -KILL "$pid" 2>/dev/null
      break
    fi
    sleep 5
  done
  wait "$pid" 2>/dev/null
  rc=$?
  end=$(date +%s)
  echo "MEM $label rc=$rc killed=$killed wall_s=$((end - start)) lines=$(wc -l < "$d/motor.log" 2>/dev/null || echo 0) bytes=$(stat -c %s "$d/motor.log" 2>/dev/null || echo 0) samples=$(wc -l < "$d/mem.tsv") last_stamp=$last_stamp"
  grep -q MOTOR_PLANT_FINISHED "$d/renode.log" && echo "  marker=yes" || echo "  marker=no"
done
echo "END_POD"