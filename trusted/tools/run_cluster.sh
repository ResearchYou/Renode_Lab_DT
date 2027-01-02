#!/bin/bash
# Inside the pod: build each firmware variant once, then fly each run.
#   run_cluster.sh "label:level:seed:panel:limit_s:variant:row" ...
# variant: stub (firmware/ as it is), policy (designs.c with the row's Cfg), lean, reset (lean
# with smoke/lean/reset.c; row 1, 2 or 3).  HC_QUANTUM_US overrides the script's quantum.
# row: the designs.c row for policy (e.g. reference, silent); "-" for stub/lean.
# A run without a MODEL line or without END failed.
set -u
WORK=${HC_WORK:-/work}
OUT=/workspace/output
BUILD=/tmp/hc_build
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1
echo "NODE ${NODE_NAME:-$(hostname)} cpus=$(nproc) t=$(date +%T)"

for spec in "$@"; do
  IFS=: read -r label level seed panel limit variant row <<< "$spec"
  key="${variant}_L${level}_${row}"
  key=${key//[^A-Za-z0-9_]/_}
  dir="$BUILD/$key"
  if [ ! -f "$dir/zephyr/zephyr.elf" ]; then
    tree="$BUILD/tree_$key"
    rm -rf "$tree"
    cp -r "$WORK/firmware" "$tree"
    flags="-DHC_LEVEL=$level"
    case "$variant" in
      stub) ;;
      policy)
        [ -f "$WORK/plans/cfg_l${level}_${row}.h" ] ||
          { echo "BUILD_FAIL $key: no cfg header for $row"; continue; }
        cp "$WORK/plans/cfg_l${level}_${row}.h" "$tree/include/hc_cfg.h"
        cp "$WORK/trusted/model/designs.c" "$WORK/trusted/model/plant.c" \
           "$WORK/trusted/model/solar.h" "$tree/src/"
        cp "$WORK/trusted/smoke/policy/main.c" "$tree/src/main.c"
        ;;
      trace)
        [ -f "$WORK/plans/cfg_l${level}_${row}.h" ] ||
          { echo "BUILD_FAIL $key: no cfg header for $row"; continue; }
        cp "$WORK/plans/cfg_l${level}_${row}.h" "$tree/include/hc_cfg.h"
        cp "$WORK/trusted/model/designs.c" "$WORK/trusted/model/plant.c" \
           "$WORK/trusted/model/solar.h" "$tree/src/"
        cp "$WORK/trusted/smoke/policy/main.c" "$tree/src/main.c"
        flags="$flags -DHC_SWEEP_TRACE=1"
        ;;
      lean)
        cp "$WORK/trusted/smoke/lean/main.c" "$tree/src/main.c"
        ;;
      reset)
        # lean with resets or register probes in it; row: 1 once, 2 for ever, 3 probe
        cp "$WORK/trusted/smoke/lean/main.c" "$tree/src/lean.inc"
        cp "$WORK/trusted/smoke/lean/reset.c" "$tree/src/main.c"
        echo CONFIG_REBOOT=y >> "$tree/prj.conf"
        flags="$flags -DHC_RESET=$row"
        ;;
      part)
        cp "$WORK/trusted/smoke/lean/parts.c" "$tree/src/main.c"
        flags="$flags -DHC_PART=$row"
        if [ "$row" = 0 ]; then
          sed -i 's/CONFIG_TICKLESS_KERNEL=n/CONFIG_TICKLESS_KERNEL=y/' "$tree/prj.conf"
        fi
        ;;
      *) echo "BUILD_FAIL $key: unknown variant $variant"; continue ;;
    esac
    if ! west build -p always -b stm32f4_disco -d "$dir" "$tree" -- "-DEXTRA_CFLAGS=$flags" \
         > "$OUT/build_$key.log" 2>&1; then
      echo "BUILD_FAIL $key"
      grep -m20 -E 'error|Error' "$OUT/build_$key.log"
      continue
    fi
    echo "BUILD_OK $key warnings=$(grep -c 'warning:' "$OUT/build_$key.log")"
    grep -m3 'warning:' "$OUT/build_$key.log"
  fi
  d="$OUT/$label"
  mkdir -p "$d"
  cp "$WORK/plans/l${level}s${seed}_${panel}.txt" "$d/plan.txt"
  python3 -B "$WORK/trusted/tools/gen_resc.py" --elf "$dir/zephyr/zephyr.elf" \
      --plan "$d/plan.txt" --out "$d" ${HC_QUANTUM_US:+--quantum-us "$HC_QUANTUM_US"} || continue
  rc=0
  /usr/bin/time -o "$d/time.txt" -f "wall=%e user=%U sys=%S maxrss_kb=%M" \
      timeout "$limit" renode --disable-xwt --console --plain -e "include @$d/run.resc" \
      > "$d/renode.log" 2>&1 < /dev/null || rc=$?
  echo "rc=$rc limit_s=$limit" > "$d/rc.txt"
  if [ -f "$d/solar.log" ] && head -1 "$d/solar.log" | grep -q '^MODEL ' && tail -1 "$d/solar.log" | grep -q '^END '; then
    echo "RENODE $label rc=$rc $(tail -1 "$d/time.txt") lines=$(wc -l < "$d/solar.log") md5=$(md5sum < "$d/solar.log" | cut -c1-12)"
    echo "  last='$(tail -1 "$d/solar.log")' $(grep -h SOLAR_PLANT "$d/renode.log" | tr '\n' ' ')"
  else
    nlines=0
    [ -f "$d/solar.log" ] && nlines=$(wc -l < "$d/solar.log")
    echo "RENODE $label rc=$rc $(tail -1 "$d/time.txt") NO_MODEL_OR_END lines=$nlines"
  fi
  grep -q SOLAR_PLANT_FINISHED "$d/renode.log" || { echo "NO_FINISHED $label"; tail -20 "$d/renode.log"; }
  grep -E -m8 'SOLAR PLANT ERROR|\[ERROR\]|error CS|Exception' "$d/renode.log"
done
echo "END_POD t=$(date +%T)"
