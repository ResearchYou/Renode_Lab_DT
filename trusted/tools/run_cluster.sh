#!/bin/bash
# uv03 build-step-1 pod: build the three smoke ELFs once, probe the GPIO input wiring and
# the hub logger, then run one-machine (16 s), 60 s pair and 90 s pair of five machines.
# All runs are timed with /usr/bin/time -v; outputs go to /workspace/output.
set -u
MODE=${1:-main}
WORK=${UV_WORK:-/work/p}
OUT=${UV_OUT:-/workspace/output}
BUILD=${UV_BUILD:-/tmp/uv_build}
export PYTHONPATH=/opt/labkit:${PYTHONPATH:-}
rm -rf "$OUT"
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1

build() { # mode dir
  local mode=$1 dir="$BUILD/$2" start=$SECONDS
  if ! west build -p always -b stm32f4_disco -d "$dir" "$WORK/trusted/smoke/fw" -- \
        -DSMOKE_MODE="$mode" -DEXTRA_DTC_OVERLAY_FILE="$WORK/trusted/smoke/fw/undaverde.overlay" \
        > "$OUT/build_$2.log" 2>&1; then
    echo "BUILD_FAIL mode=$mode dir=$2"
    tail -60 "$OUT/build_$2.log"
    exit 1
  fi
  echo "BUILD_OK mode=$mode dir=$2 seconds=$((SECONDS - start)) size=$(stat -c %s "$dir/zephyr/zephyr.elf")"
}

run_renode() { # dir timeout
  local dir=$1 tmo=$2
  local rc=0
  # UV_KIT=1: as the grader runs it (labkit holds standard input open: with it at end of
  # file, as below, Renode's console spins on a second processor)
  if [ -n "${UV_KIT:-}" ]; then
    /usr/bin/time -v -o "$dir/time.txt" python3 -c '
import sys
from labkit.resc import run_renode
done = run_renode(sys.argv[1], sys.argv[2], timeout_s=float(sys.argv[3]))
print("KIT wall_s=%s cpu_s=%s rc=%s end=%s" % (done["wall_seconds"], done["cpu_seconds"], done["exit_code"], done["end_reached"]), file=sys.stderr)
' "$dir/run.resc" "$dir/renode.log" "$tmo" 2> "$dir/kit.txt" || rc=$?
    grep KIT "$dir/kit.txt" >&2 || tail -5 "$dir/kit.txt" >&2
    echo "$rc"
    return
  fi
  timeout "$tmo" /usr/bin/time -v -o "$dir/time.txt" renode --disable-xwt --console --plain \
      -e "include @$dir/run.resc" > "$dir/renode.log" 2>&1 < /dev/null || rc=$?
  echo "$rc"
}

run_named() { # label mode seconds elf flags...
  local label=$1; shift
  local d="$OUT/$label"
  mkdir -p "$d"
  if ! python3 "$WORK/trusted/tools/gen_resc.py" --out "$d" --wiring "$WIRING" --hub "$HUB" "$@" \
        > "$d/gen.log" 2>&1; then
    echo "GEN_FAIL label=$label"; cat "$d/gen.log"; return 1
  fi
  local rc
  rc=$(run_renode "$d" 1200)
  local wall user sys rss
  wall=$(grep -E 'Elapsed \(wall clock\)' "$d/time.txt" 2>/dev/null | sed 's/.*: //')
  user=$(grep -F 'User time' "$d/time.txt" 2>/dev/null | awk '{print $NF}')
  sys=$(grep -F 'System time' "$d/time.txt" 2>/dev/null | awk '{print $NF}')
  rss=$(grep -F 'Maximum resident' "$d/time.txt" 2>/dev/null | awk '{print $NF}')
  echo "RENODE label=$label rc=$rc wall=${wall:-?} user=${user:-?} sys=${sys:-?} maxrss_kb=${rss:-?}"
  if [ "$HUB" = "builtin" ] && [ -f "$d/centre.log" ] && [ -f "$d/centre.radio" ]; then
    python3 "$WORK/trusted/tools/make_buslog.py" "$d" || true
  fi
}

WIRING=A
HUB=builtin

build_cfg() { # mode dir "extra cmake args" (soft: returns 1 on failure)
  local mode=$1 dir="$BUILD/$2" extra=${3:-} start=$SECONDS
  if ! west build -p always -b stm32f4_disco -d "$dir" "$WORK/trusted/smoke/fw" -- \
        -DSMOKE_MODE="$mode" -DEXTRA_DTC_OVERLAY_FILE="$WORK/trusted/smoke/fw/undaverde.overlay" $extra \
        > "$OUT/build_$2.log" 2>&1; then
    echo "BUILD_FAIL mode=$mode dir=$dir extra=$extra"
    tail -30 "$OUT/build_$2.log"
    return 1
  fi
  echo "BUILD_OK mode=$mode dir=$dir extra=$extra seconds=$((SECONDS - start)) size=$(stat -c %s "$dir/zephyr/zephyr.elf")"
  return 0
}

# list mode: run_cluster.sh list "label,build,quantum_us,seconds[,gen_resc flags]" ...
# build is base|t1|tl|l10|all (four controllers) or cal<N> (one machine, CAL_ITERS=N).
if [ "$MODE" = "list" ]; then
  shift
  for spec in "$@"; do
    IFS=, read -r label bld quantum seconds flags <<< "$spec"
    elf="$BUILD/$bld/zephyr/zephyr.elf"
    if [ ! -f "$elf" ]; then
      case "$bld" in
        base) build_cfg 2 "$bld" ;;
        t1) build_cfg 2 "$bld" "-DCONFIG_SYS_CLOCK_TICKS_PER_SEC=1000" ;;
        tl) build_cfg 2 "$bld" "-DCONFIG_TICKLESS_KERNEL=y" ;;
        l10) build_cfg 2 "$bld" "-DUV_LOOP_MS=10" ;;
        all) build_cfg 2 "$bld" "-DCONFIG_SYS_CLOCK_TICKS_PER_SEC=1000 -DCONFIG_TICKLESS_KERNEL=y -DUV_LOOP_MS=10" ;;
        cal*) build_cfg 1 "$bld" "-DUV_CAL_ITERS=${bld#cal}" ;;
        *) echo "UNKNOWN_BUILD $bld" ;;
      esac
    fi
    if [ ! -f "$elf" ]; then echo "RENODE label=$label rc=skip_build_failed"; continue; fi
    case "$bld" in
      cal*) run_named "$label" --mode one --seconds "$seconds" --quantum-us "$quantum" --elf-one "$elf" $flags ;;
      *) run_named "$label" --mode five_csharp --seconds "$seconds" --quantum-us "$quantum" --elf-ctl "$elf" $flags ;;
    esac
  done
  echo "END_POD"
  exit 0
fi

# uv06 mode: run_cluster.sh uv06 "label,level,seed,seconds,build[,badplan]" ...
# The plan of corridor.py, played on the twin. build is base (2000 Hz) or t10k.
if [ "$MODE" = "uv06" ]; then
  shift
  for spec in "$@"; do
    IFS=, read -r label level seed seconds bld bad <<< "$spec"
    elf="$BUILD/$bld/zephyr/zephyr.elf"
    if [ ! -f "$elf" ]; then
      case "$bld" in
        base) build_cfg 2 "$bld" ;;
        t10k) build_cfg 2 "$bld" "-DCONFIG_SYS_CLOCK_TICKS_PER_SEC=10000" ;;
        *) echo "UNKNOWN_BUILD $bld" ;;
      esac
    fi
    if [ ! -f "$elf" ]; then echo "RENODE label=$label rc=skip_build_failed"; continue; fi
    d="$OUT/$label"
    mkdir -p "$d"
    python3 "$WORK/trusted/model/corridor.py" plan --seed "$seed" --level "$level" --out "$d/plan"
    if [ "$bad" = "badplan" ]; then sed -i 's/^edge /egde /' "$d/plan/head1.plan"; fi
    python3 "$WORK/trusted/tools/gen_resc.py" --plan "$d/plan" --elf-ctl "$elf" --out "$d" \
        --seconds "$seconds" > "$d/gen.log" 2>&1 || { echo "GEN_FAIL label=$label"; cat "$d/gen.log"; continue; }
    rc=$(run_renode "$d" 600)
    wall=$(grep -E 'Elapsed \(wall clock\)' "$d/time.txt" 2>/dev/null | sed 's/.*: //')
    rss=$(grep -F 'Maximum resident' "$d/time.txt" 2>/dev/null | awk '{print $NF}')
    echo "RENODE label=$label level=$level seed=$seed seconds=$seconds rc=$rc wall=${wall:-?} maxrss_kb=${rss:-?}"
    grep -h -m4 -E 'UV PLAN ERROR|Error|error' "$d/renode.log" | head -4
    grep -h 'SMOKE CFG' "$d"/console*.log
    grep -h 'SYST_RVR' "$d"/io*.log | tr '\n' ' '; echo
  done
  echo "END_POD"
  exit 0
fi

# tree mode: run_cluster.sh tree DIR "label,level,seed,seconds" ...
# Build the firmware tree DIR (given main.c, so the base plan goes into the configuration
# block) once and fly the plans of corridor.py on it.
if [ "$MODE" = "tree" ]; then
  tree=$2
  shift 2
  elf="$BUILD/tree/zephyr/zephyr.elf"
  start=$SECONDS
  if ! west build -p always -b stm32f4_disco -d "$BUILD/tree" "$WORK/$tree" > "$OUT/build_tree.log" 2>&1; then
    echo "BUILD_FAIL tree=$tree"; tail -40 "$OUT/build_tree.log"; exit 1
  fi
  echo "BUILD_OK tree=$tree seconds=$((SECONDS - start)) warnings=$(grep -c 'warning:' "$OUT/build_tree.log")"
  grep 'warning:' "$OUT/build_tree.log" | head -5
  /usr/bin/time -f "HOST_SUITE wall=%es user=%Us sys=%Ss maxrss_kb=%M" \
      python3 "$WORK/trusted/native/suite.py" "$WORK/$tree" 2>&1 | tail -6
  for spec in "$@"; do
    IFS=, read -r label level seed seconds <<< "$spec"
    d="$OUT/$label"
    mkdir -p "$d"
    python3 "$WORK/trusted/model/corridor.py" plan --seed "$seed" --level "$level" --out "$d/plan"
    python3 "$WORK/trusted/tools/gen_resc.py" --plan "$d/plan" --elf-ctl "$elf" --out "$d" \
        --seconds "$seconds" --base-plan > "$d/gen.log" 2>&1 || { echo "GEN_FAIL label=$label"; cat "$d/gen.log"; continue; }
    rc=$(run_renode "$d" 600)
    wall=$(grep -E 'Elapsed \(wall clock\)' "$d/time.txt" 2>/dev/null | sed 's/.*: //')
    rss=$(grep -F 'Maximum resident' "$d/time.txt" 2>/dev/null | awk '{print $NF}')
    cpu=$(awk -F': ' '/User time|System time/ {s+=$2} END {printf "%.1f", s}' "$d/time.txt")
    echo "RENODE label=$label level=$level seed=$seed seconds=$seconds rc=$rc wall=${wall:-?} cpu_s=${cpu:-?} maxrss_kb=${rss:-?}"
    /usr/bin/time -f "VALIDATOR label=$label wall=%es user=%Us maxrss_kb=%M" \
        python3 "$WORK/trusted/model/corridor.py" judge --seed "$seed" --level "$level" "$d" 2>&1 | head -12
    grep -h -m4 -E 'UV PLAN ERROR|UV ERROR|Error|error' "$d/renode.log" "$d"/console*.log | head -4
    grep -h 'UV CFG' "$d"/console*.log
    echo "BTN_SEEN $(for i in 0 1 2 3; do grep -c 'UV BTN' "$d/console$i.log"; done | tr '\n' ' ')"
  done
  echo "END_POD"
  exit 0
fi

build 1 one
build 2 ctl
if [ "$MODE" = "main" ]; then build 3 centre; fi

ELF_ONE="$BUILD/one/zephyr/zephyr.elf"
ELF_CTL="$BUILD/ctl/zephyr/zephyr.elf"
ELF_CENTRE="$BUILD/centre/zephyr/zephyr.elf"


# Probe the three wiring attempts on one machine, 0.5 virtual s each.
WIRING=""
for w in A B C; do
  d="$OUT/probe_wire_$w"
  mkdir -p "$d"
  if ! python3 "$WORK/trusted/tools/gen_resc.py" --mode one --seconds 0.5 --wiring "$w" \
        --elf-one "$ELF_ONE" --out "$d" > "$d/gen.log" 2>&1; then
    echo "PROBE wiring=$w GEN_FAIL"
    continue
  fi
  rc=$(run_renode "$d" 120)
  edges=$(grep -c -E ' (MAIN_|CROSS_|PED_)[RYG] ' "$d/lamps0.log" 2>/dev/null || echo 0)
  straps=$(grep -c "SMOKE STRAPS id=3" "$d/console0.log" 2>/dev/null || echo 0)
  echo "PROBE wiring=$w rc=$rc lamp_lines=$edges strap_id3=$straps"
  if [ "$edges" -gt 8 ] && [ "$straps" -ge 1 ]; then WIRING=$w; break; fi
  if [ "$rc" != "0" ]; then echo "PROBE wiring=$w renode_tail:"; tail -8 "$d/renode.log"; fi
done
if [ -z "$WIRING" ]; then
  echo "WIRING_FAIL none of A B C drove the board inputs"
  WIRING=A
fi
echo "WIRING_CHOSEN $WIRING"

# Probe BusLogger on the centre alone, 0.8 virtual s.
d="$OUT/probe_hub"
mkdir -p "$d"
HUB=builtin
if python3 "$WORK/trusted/tools/gen_resc.py" --mode centre_only --seconds 0.8 --hub logger \
      --elf-centre "$ELF_CENTRE" --out "$d" > "$d/gen.log" 2>&1; then
  rc=$(run_renode "$d" 120)
  n=$(grep -c "crc_ok=1" "$d/bus.log" 2>/dev/null || true); n=${n:-0}
  echo "PROBE hub=logger rc=$rc crc_ok_lines=$n"
  if [ "$n" -ge 1 ]; then HUB=logger; else echo "BUSLOGGER_FAIL"; tail -20 "$d/renode.log"; fi
else
  echo "PROBE hub=logger GEN_FAIL"
fi
echo "HUB_CHOSEN $HUB"



if [ "$MODE" = "cost" ] || [ "$MODE" = "late" ]; then
  WIRING=A
  HUB=builtin
fi

if [ "$MODE" = "cost" ]; then
  build_cfg 2 ctl "" || true
  build_cfg 2 ctl_t1 "-DCONFIG_SYS_CLOCK_TICKS_PER_SEC=1000" || true
  build_cfg 2 ctl_tl "-DCONFIG_TICKLESS_KERNEL=y" || true
  build_cfg 2 ctl_l10 "-DUV_LOOP_MS=10" || true
  build_cfg 2 ctl_all "-DCONFIG_SYS_CLOCK_TICKS_PER_SEC=1000 -DCONFIG_TICKLESS_KERNEL=y -DUV_LOOP_MS=10" || true
  cfg_run() { # label elf quantum_us
    local label=$1 elf=$2 q=$3
    if [ ! -f "$elf" ]; then echo "RENODE label=$label rc=skip_build_failed"; return 0; fi
    run_named "$label" --mode five_csharp --seconds 60 --elf-ctl "$elf" --quantum-us "$q"
  }
  cfg_run cost_B0 "$BUILD/ctl/zephyr/zephyr.elf" 100
  cfg_run cost_Q1 "$BUILD/ctl/zephyr/zephyr.elf" 1000
  cfg_run cost_Q5 "$BUILD/ctl/zephyr/zephyr.elf" 5000
  cfg_run cost_T1 "$BUILD/ctl_t1/zephyr/zephyr.elf" 100
  cfg_run cost_TL "$BUILD/ctl_tl/zephyr/zephyr.elf" 100
  cfg_run cost_L10 "$BUILD/ctl_l10/zephyr/zephyr.elf" 100
  cfg_run cost_ALL "$BUILD/ctl_all/zephyr/zephyr.elf" 5000
  echo "SUMMARY mode=cost"
  echo "END_POD"
  exit 0
fi

if [ "$MODE" = "late" ]; then
  build_cfg 2 ctl_all "-DCONFIG_SYS_CLOCK_TICKS_PER_SEC=1000 -DCONFIG_TICKLESS_KERNEL=y -DUV_LOOP_MS=10" || true
  ALL_ELF="$BUILD/ctl_all/zephyr/zephyr.elf"
  if [ -f "$ALL_ELF" ]; then
    run_named all90a --mode five_csharp --seconds 90 --elf-ctl "$ALL_ELF" --quantum-us 5000
    run_named all90b --mode five_csharp --seconds 90 --elf-ctl "$ALL_ELF" --quantum-us 5000
    for f in lamps0.log lamps1.log lamps2.log lamps3.log bus.log; do
      a="$OUT/all90a/$f"; b="$OUT/all90b/$f"
      if cmp -s "$a" "$b"; then echo "CMP all pair=90 file=$f identical"
      else echo "CMP all pair=90 file=$f DIFFER $a $b"; fi
    done
  else
    echo "RENODE label=all90a rc=skip_build_failed"
    echo "RENODE label=all90b rc=skip_build_failed"
  fi
  for n in 0 1000 10000; do
    build_cfg 1 "one_c$n" "-DUV_CAL_ITERS=$n" || true
  done
  for n in 0 1000 10000; do
    elf="$BUILD/one_c$n/zephyr/zephyr.elf"
    if [ -f "$elf" ]; then
      run_named "cal_$n" --mode one --seconds 16 --elf-one "$elf"
    else
      echo "RENODE label=cal_$n rc=skip_build_failed"
    fi
  done
  echo "SUMMARY mode=late"
  echo "END_POD"
  exit 0
fi

if [ "$MODE" = "quick" ]; then
  run_named one_fix --mode one --seconds 16 --elf-one "$ELF_ONE"
  d="$OUT/probe_csharp"
  mkdir -p "$d"
  python3 "$WORK/trusted/tools/gen_resc.py" --mode five_csharp --seconds 1.0 \
      --elf-ctl "$ELF_CTL" --out "$d" > "$d/gen.log" 2>&1 || true
  rc=0
  if [ -f "$d/run.resc" ]; then rc=$(run_renode "$d" 180); fi
  edges=$(grep -c " PED_G " "$d/lamps0.log" 2>/dev/null || true); edges=${edges:-0}
  busl=$(grep -c "crc_ok=1" "$d/bus.log" 2>/dev/null || true); busl=${busl:-0}
  echo "PROBE csharp rc=$rc pedg=$edges bus=$busl"
  if [ "$edges" -ge 2 ] && [ "$busl" -ge 1 ]; then
    for pair in 60a 60b 90a 90b; do
      secs=${pair:0:2}
      run_named "fallback$pair" --mode five_csharp --seconds "$secs" --elf-ctl "$ELF_CTL"
    done
    for pair in 60 90; do
      for f in lamps0.log lamps1.log lamps2.log lamps3.log bus.log; do
        a="$OUT/fallback${pair}a/$f"; b="$OUT/fallback${pair}b/$f"
        if cmp -s "$a" "$b"; then echo "CMP fallback pair=$pair file=$f identical"
        else echo "CMP fallback pair=$pair file=$f DIFFER $a $b"; fi
      done
    done
  else
    echo "CSHARP_FAIL"; tail -20 "$d/renode.log" 2>/dev/null
  fi
  echo "SUMMARY mode=quick"
  echo "END_POD"
  exit 0
fi

run_named one --mode one --seconds 16 --elf-one "$ELF_ONE"
for pair in 60a 60b 90a 90b; do
  secs=${pair:0:2}
  run_named "five$pair" --mode five --seconds "$secs" --elf-ctl "$ELF_CTL" --elf-centre "$ELF_CENTRE"
done

for pair in 60 90; do
  for f in lamps0.log lamps1.log lamps2.log lamps3.log bus.log; do
    a="$OUT/five${pair}a/$f"; b="$OUT/five${pair}b/$f"
    if cmp -s "$a" "$b"; then echo "CMP pair=$pair file=$f identical"
    else echo "CMP pair=$pair file=$f DIFFER $a $b"; fi
  done
done

echo "SUMMARY wiring=$WIRING hub=$HUB"
echo "END_POD"