#!/bin/bash
# tm06 variants pod: one build per variant tree (reference + patch), then seeds 1 and 2
# run A and run B, judged with judge.py --json.  Outcome per row goes to OUT/variants.jsonl.
set -u
WORK=${TM_WORK:-/work/p}
OUT=${TM_OUT:-/workspace/output}
BUILD=${TM_BUILD:-/tmp/tm06_var}
export PYTHONPATH=/opt/labkit:${PYTHONPATH:-}
mkdir -p "$OUT" "$BUILD"
cd "$WORK" || exit 1

now_ms() { echo $(( $(date +%s%N) / 1000000 )); }
note() { echo "$@" | tee -a "$OUT/summary.txt"; }
: > "$OUT/variants.jsonl"
: > "$OUT/times.tsv"
L1_VARIANTS=${TM_L1_VARIANTS-no_soft_reset reset_nowait no_id_check two_frames prom_crc_unchecked reserved_write starter_l1}
L2_VARIANTS=${TM_L2_VARIANTS-drain_delayed_6ms bad_prom_no_fault fifo_per_sample no_retry starter_l2}

run_variant() { # name level
  local name=$1 level=$2
  local tree="$BUILD/$name" ref="$WORK/reference/firmware-l$level" elf t0 rc
  rm -rf "$tree"
  cp -a "$ref" "$tree"
  if ! python3 "$WORK/trusted/tools/apply_patch.py" "$WORK/trusted/mutations/l$level/$name.patch" \
        "$tree" > "$OUT/patch-$name.log" 2>&1; then
    note "PATCH_FAIL $name"
    return 1
  fi
  t0=$(now_ms)
  if ! west build -p always -b stm32f4_disco -d "$BUILD/b-$name" "$tree" -- \
        -DEXTRA_DTC_OVERLAY_FILE="$tree/boards/tm24_spi.overlay" \
        > "$OUT/build-$name.log" 2>&1; then
    echo -e "build\t$level\t$name\t$(( $(now_ms) - t0 ))" >> "$OUT/times.tsv"
    note "BUILD_FAIL $name"
    return 1
  fi
  echo -e "build\t$level\t$name\t$(( $(now_ms) - t0 ))" >> "$OUT/times.tsv"
  elf="$BUILD/b-$name/zephyr/zephyr.elf"
  for seed in 1 2; do
    local pair="$name-s$seed"
    local run
    for run in a b; do
      local dir="$OUT/$pair/$run"
      mkdir -p "$dir"
      if ! python3 "$WORK/trusted/tools/gen_resc.py" --seed "$seed" --level "$level" \
            --run "$run" --elf "$elf" --out "$dir" > "$dir/gen.log" 2>&1; then
        note "GEN_FAIL $pair-$run"
        continue
      fi
      t0=$(now_ms)
      rc=0
      timeout 300 renode --disable-xwt --console -e "include @$dir/run.resc" \
          > "$dir/renode.log" 2>&1 < /dev/null || rc=$?
      echo -e "run_$run\t$level\t$pair\t$(( $(now_ms) - t0 ))" >> "$OUT/times.tsv"
    done
    local t0j=$(( $(date +%s%N) / 1000000 ))
    local jrc=0
    python3 "$WORK/trusted/tools/judge.py" "$OUT/$pair" --level "$level" --json \
        > "$OUT/$pair/judge.json" 2>&1 || jrc=$?
    echo -e "validator\t$level\t$pair\t$(( $(date +%s%N) / 1000000 - t0j ))" >> "$OUT/times.tsv"
    python3 - "$name" "$level" "$seed" "$jrc" "$OUT/$pair/judge.json" <<'PY' >> "$OUT/variants.jsonl"
import json, sys
name, level, seed, jrc, path = sys.argv[1:6]
text = open(path).read().strip().splitlines()
doc = {"name": name, "level": int(level), "seed": int(seed), "code": int(jrc)}
try:
    j = json.loads(text[-1])
    doc.update({"verdict": j["verdict"], "failed": j["failed"], "void": j["void"]})
except Exception as exc:
    doc.update({"verdict": "error", "error": str(exc), "raw": text[-3:]})
print(json.dumps(doc))
PY
    note "VARIANT name=$name level=$level seed=$seed rc=$jrc"
  done
}

for name in $L1_VARIANTS; do run_variant "$name" 1; done
for name in $L2_VARIANTS; do run_variant "$name" 2; done
note "VARIANTS_POD_DONE"
