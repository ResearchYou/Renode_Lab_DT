#!/bin/bash
# Inside the pod: build each firmware once, then fly each run.
#   run_cluster.sh "label,app,tickless,plan,defs,limit_s" ...
# app: smoke, a probe of trusted/smoke/probes, or participant trees of $WORK joined by ":" and
# laid over firmware/ in that order (then tickless is "-": the trees' app.conf decides); plan: a file of
# $WORK/plans (without .txt); defs: -D macros joined by "+" (may be empty); limit_s: wall
# seconds Renode may take.
set -u
WORK=${QT_WORK:-/work/p}
OUT=/workspace/output
BUILD=/tmp/qt_build
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1

for spec in "$@"; do
  IFS=, read -r label app tickless plan defs limit <<< "$spec"
  key="${app//[^A-Za-z0-9]/_}_${tickless//-/x}_${defs//[^A-Za-z0-9]/_}"
  dir="$BUILD/$key"
  if [ ! -f "$dir/zephyr/zephyr.elf" ]; then
    tree="$BUILD/tree_$key"
    cp -r "$WORK/firmware" "$tree"
    if [ "$tickless" = - ]; then
      for over in ${app//:/ }; do cp -r "$WORK/$over/." "$tree/"; done
    else
      if [ "$app" = smoke ]; then
        cp "$WORK/trusted/smoke/smoke.c" "$tree/src/app.c"
      else
        cp "$WORK/trusted/smoke/probes/$app.c" "$tree/src/app.c"
      fi
      cp "$WORK/trusted/smoke/meter_pure.c" "$tree/src/meter_pure.c"
      cp "$WORK/trusted/smoke/smoke.h" "$tree/include/"
      printf 'CONFIG_TICKLESS_KERNEL=%s\n' "$tickless" > "$tree/app.conf"
    fi
    flags=""
    for d in ${defs//+/ }; do flags="$flags -D$d"; done
    if ! west build -p always -b stm32f4_disco -d "$dir" "$tree" -- \
         -DEXTRA_CFLAGS="$flags" > "$OUT/build_$key.log" 2>&1; then
      echo "BUILD_FAIL $key"
      grep -m20 -E 'error|Error' "$OUT/build_$key.log"
      continue
    fi
    echo "BUILD_OK $key warnings=$(grep -c 'warning:' "$OUT/build_$key.log")"
    grep -m5 'warning:' "$OUT/build_$key.log"
    grep -E '^CONFIG_(TICKLESS_KERNEL|SYS_CLOCK_TICKS_PER_SEC|ASSERT)=' "$dir/zephyr/.config"
  fi
  d="$OUT/$label"
  mkdir -p "$d"
  cp "$WORK/plans/$plan.txt" "$d/plan.txt"
  python3 "$WORK/trusted/tools/gen_resc.py" --elf "$dir/zephyr/zephyr.elf" --plan "$d/plan.txt" \
      --out "$d" || continue
  rc=0
  timeout "$limit" /usr/bin/time -v -o "$d/time.txt" renode --disable-xwt --console --plain \
      -e "include @$d/run.resc" > "$d/renode.log" 2>&1 < /dev/null || rc=$?
  wall=$(grep -E 'Elapsed \(wall clock\)' "$d/time.txt" | sed 's/.*: //')
  rss=$(grep -F 'Maximum resident' "$d/time.txt" | awk '{print $NF}')
  echo "RENODE $label rc=$rc wall=$wall maxrss_kb=$rss lines=$(wc -l < "$d/peer.log") bytes=$(stat -c %s "$d/peer.log") first='$(head -1 "$d/peer.log")' last='$(tail -1 "$d/peer.log")'"
  grep -E -m1 'METER_PEER_FINISHED' "$d/renode.log" || echo "NO_MARKER $label"
  grep -E -m8 'METER PLAN ERROR|\[ERROR\]|error CS|Exception' "$d/renode.log"
  grep -E -m6 'FAULT|ASSERT|fault' "$d/console.log" 2>/dev/null
  grep -m2 ' CUT ' "$d/peer.log"
done
echo "END_POD"
