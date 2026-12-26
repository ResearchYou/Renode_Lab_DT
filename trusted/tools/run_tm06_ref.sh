#!/bin/bash
# tm06 reference pod: level 1 and level 2 C reference, host suite in C, the two-run
# evaluation at seeds 1, 2, 3, 977 and 4242, seed 1 again for the byte comparison, judge
# every run directory and replay every model log with the oracle.  Timing per phase is
# written to OUT/times.tsv; wall time of every Renode run comes from /usr/bin/time -v.
set -u
WORK=${TM_WORK:-/work/p}
OUT=${TM_OUT:-/workspace/output}
BUILD=${TM_BUILD:-/tmp/tm06_build}
export PYTHONPATH=/opt/labkit:${PYTHONPATH:-}
mkdir -p "$OUT" "$BUILD"
: > "$OUT/times.tsv"
cd "$WORK" || exit 1

now_ms() { echo $(( $(date +%s%N) / 1000000 )); }
note() { echo "$@" | tee -a "$OUT/summary.txt"; }
mark() { echo -e "$1\t$2\t$3\t$(( $(now_ms) - $4 ))" >> "$OUT/times.tsv"; }

build_ref() { # level
  local level=$1 dir="$BUILD/l$1" t0
  t0=$(now_ms)
  if ! west build -p always -b stm32f4_disco -d "$dir" "$WORK/reference/firmware-l$level" -- \
        -DEXTRA_DTC_OVERLAY_FILE="$WORK/reference/firmware-l$level/boards/tm24_spi.overlay" \
        > "$OUT/build_l$level.log" 2>&1; then
    mark build "$level" l$level "$t0"
    note "BUILD_FAIL level=$level"
    tail -60 "$OUT/build_l$level.log"
    return 1
  fi
  mark build "$level" l$level "$t0"
  note "BUILD_OK level=$level ms=$(( $(now_ms) - $t0 )) elf=$(stat -c %s "$dir/zephyr/zephyr.elf")"
}

host_suite() { # level
  local level=$1 t0 rc=0
  t0=$(now_ms)
  bash "$WORK/reference/firmware-l$level/tests/run.sh" > "$OUT/host_l$level.log" 2>&1 || rc=$?
  mark host "$level" host "$t0"
  note "HOST_SUITE level=$level rc=$rc ms=$(( $(now_ms) - $t0 ))"
  cat "$OUT/host_l$level.log" >> "$OUT/summary.txt"
  return $rc
}

run_one() { # pair level seed run elf
  local pair=$1 level=$2 seed=$3 run=$4 elf=$5
  local out="$OUT/$pair/$run" t0 rc=0
  mkdir -p "$out"
  if ! python3 "$WORK/trusted/tools/gen_resc.py" --seed "$seed" --level "$level" \
        --run "$run" --elf "$elf" --out "$out" > "$out/gen.log" 2>&1; then
    note "GEN_FAIL pair=$pair-$run"
    cat "$out/gen.log"
    return 1
  fi
  t0=$(now_ms)
  /usr/bin/time -v -o "$out/time.txt" timeout 300 renode --disable-xwt --console \
      -e "include @$out/run.resc" > "$out/renode.log" 2>&1 < /dev/null || rc=$?
  mark "run_$run" "$level" "$pair" "$t0"
  local wall user sys rss
  wall=$(grep -F 'Elapsed (wall clock)' "$out/time.txt" 2>/dev/null | sed 's/.*: //')
  user=$(grep -F 'User time' "$out/time.txt" 2>/dev/null | awk '{print $NF}')
  sys=$(grep -F 'System time' "$out/time.txt" 2>/dev/null | awk '{print $NF}')
  rss=$(grep -F 'Maximum resident' "$out/time.txt" 2>/dev/null | awk '{print $NF}')
  note "RENODE label=$pair-$run rc=$rc wall=${wall:-?} user=${user:-?} sys=${sys:-?} maxrss_kb=${rss:-?}"
  if [ -f "$out/tm24.log" ]; then
    python3 "$WORK/trusted/tools/oracle.py" --log "$out/tm24.log" --plan "$out/plan.txt" \
        > "$out/oracle.txt" 2>&1
    local orc=$?
    note "ORACLE label=$pair-$run rc=$orc $(head -1 "$out/oracle.txt")"
  else
    note "NO_LOG label=$pair-$run"
  fi
  return 0
}

judge_pair() { # label level
  local pair=$1 level=$2 t0 rc=0
  t0=$(now_ms)
  python3 "$WORK/trusted/tools/judge.py" "$OUT/$pair" --level "$level" \
      > "$OUT/$pair/judge.txt" 2>&1 || rc=$?
  mark validator "$level" "$pair" "$t0"
  note "JUDGE label=$pair level=$level rc=$rc ms=$(( $(now_ms) - $t0 ))"
  cat "$OUT/$pair/judge.txt" >> "$OUT/summary.txt"
}

run_pair() { # label level seed elf
  local label=$1 level=$2 seed=$3 elf=$4
  run_one "$label" "$level" "$seed" a "$elf" || return 1
  run_one "$label" "$level" "$seed" b "$elf" || return 1
  judge_pair "$label" "$level"
}

build_ref 1 || exit 1
build_ref 2 || exit 1
host_suite 1
host_suite 2

ELF1="$BUILD/l1/zephyr/zephyr.elf"
ELF2="$BUILD/l2/zephyr/zephyr.elf"
for seed in 1 2 3 977 4242; do
  run_pair "l1-s$seed" 1 "$seed" "$ELF1"
  run_pair "l2-s$seed" 2 "$seed" "$ELF2"
done
run_pair "l1-s1-again" 1 1 "$ELF1"
run_pair "l2-s1-again" 2 1 "$ELF2"

for level in 1 2; do
  for run in a b; do
    for f in tm24.log uart.log; do
      if cmp -s "$OUT/l$level-s1/$run/$f" "$OUT/l$level-s1-again/$run/$f"; then
        note "CMP l$level $run/$f identical"
      else
        note "CMP l$level $run/$f DIFFER"
      fi
    done
  done
done
note "REF_POD_DONE"
