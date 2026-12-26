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

build 1 one
build 2 ctl
if [ "$MODE" = "main" ]; then build 3 centre; fi

ELF_ONE="$BUILD/one/zephyr/zephyr.elf"
ELF_CTL="$BUILD/ctl/zephyr/zephyr.elf"
ELF_CENTRE="$BUILD/centre/zephyr/zephyr.elf"

run_renode() { # dir timeout
  local dir=$1 tmo=$2
  local rc=0
  timeout "$tmo" /usr/bin/time -v -o "$dir/time.txt" renode --disable-xwt --console --plain \
      -e "include @$dir/run.resc" > "$dir/renode.log" 2>&1 < /dev/null || rc=$?
  echo "$rc"
}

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