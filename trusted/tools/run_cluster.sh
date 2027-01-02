#!/bin/bash
# Inside the pod (cwd /work, a staged tree): build P once and each firmware variant once, fly each run.
#   run_cluster.sh "label:plan:row:wall_limit_s" ...
# plan: a name in plans/ (l1s1, l2s1-x). row: "stub" (firmware/ as it is) or "smoke" with switches
# joined by "+" after it, e.g. smoke+SG_MASK_IGNORED, smoke+SG_LOOK_US=40000+SG_CLIENTS_FIRST.
# "ref1", "ref2", "start1", "start2": the three files of a reference or of a level's starter,
# built with -Wextra and no -D.
set -u
WORK=${SG_WORK:-/work}
OUT=/workspace/output
BUILD=/tmp/sg_build
BOARD=stm32f746g_disco
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1

build() { # dir source flags
  west build -p always -b $BOARD -d "$1" "$2" -- "-DEXTRA_CFLAGS=$3" > "$OUT/build_$(basename "$1").log" 2>&1
}

if ! build "$BUILD/p" "$WORK/trusted/bench" ""; then
  echo BUILD_FAIL p
  grep -m30 -E 'error|overflow' "$OUT/build_p.log"
  exit 1
fi
echo "BUILD_OK p warnings=$(grep -c 'warning:' "$OUT/build_p.log")"
grep -m5 'warning:' "$OUT/build_p.log"

for spec in "$@"; do
  IFS=: read -r label plan row limit <<< "$spec"
  key="s_${row//[^A-Za-z0-9]/_}"
  dir="$BUILD/$key"
  if [ ! -f "$dir/zephyr/zephyr.elf" ]; then
    tree="$BUILD/tree_$key"
    rm -rf "$tree"
    cp -r "$WORK/firmware" "$tree"
    flags=""
    IFS=+ read -ra parts <<< "$row"
    case "${parts[0]}" in
      smoke) cp "$WORK"/trusted/smoke/smoke/*.c "$tree/src/" ;;
      ref1) cp "$WORK"/reference/firmware-l1/src/* "$tree/src/"; flags="-Wextra" ;;
      ref2) cp "$WORK"/reference/firmware-l2/src/* "$tree/src/"; flags="-Wextra" ;;
      start1) flags="-Wextra" ;;
      start2) cp "$WORK"/levels/2/firmware/src/* "$tree/src/"; flags="-Wextra" ;;
    esac
    for d in "${parts[@]:1}"; do flags="$flags -D$d"; done
    if ! build "$dir" "$tree" "$flags"; then
      echo "BUILD_FAIL $key"
      grep -m20 -E 'error|Error' "$OUT/build_$key.log"
      continue
    fi
    echo "BUILD_OK $key warnings=$(grep -c 'warning:' "$OUT/build_$key.log")" \
      "in the participant's files=$(grep -cE 'src/(sg_pure\.[ch]|server\.c):[0-9]+:[0-9]+: warning:' "$OUT/build_$key.log")"
    grep -m5 'warning:' "$OUT/build_$key.log"
  fi
  d="$OUT/$label"
  mkdir -p "$d"
  head -c -1 "$WORK/plans/$plan.bin" > "$d/plan.txt"
  python3 -B "$WORK/trusted/tools/gen_resc.py" --s "$dir/zephyr/zephyr.elf" --p "$BUILD/p/zephyr/zephyr.elf" \
      --plan "$WORK/plans/$plan.bin" --out "$d" || continue
  rc=0
  /usr/bin/time -o "$d/time.txt" -f "wall=%e user=%U sys=%S maxrss_kb=%M" \
      timeout "$limit" renode --disable-xwt --console --plain -e "include @$d/run.resc" \
      > "$d/renode.log" 2>&1 < <(sleep "$limit") || rc=$?
  echo "RENODE $label rc=$rc $(tail -1 "$d/time.txt") frames=$(wc -l < "$d/frames.txt") p=$(wc -l < "$d/p.log") $(tail -1 "$d/p.log" | tr -d '\r')"
  echo "  md5 frames=$(md5sum < "$d/frames.txt" | cut -c1-12) p=$(md5sum < "$d/p.log" | cut -c1-12) cap='$(tail -1 "$d/frames.txt")'"
  grep -E -m5 '\[ERROR\]|Exception|rror' "$d/renode.log"
done
find "$OUT" -name capture.py -delete
