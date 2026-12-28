#!/bin/bash
# Put what a pod needs (and nothing else: the tree holds the owner's credential file) into DIR.
#   stage.sh DIR
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
rm -rf "$1"
mkdir -p "$1/trusted"
cp -r "$ROOT/firmware" "$ROOT/reference" "$1/"
cp -r "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/smoke" "$1/trusted/"
python3 -B "$ROOT/trusted/tools/gen_measure_plans.py" "$1/plans"
# one directory of sources a patch of trusted/smoke/{wrong,variants}: variants/<name>/src
for p in "$ROOT"/trusted/smoke/wrong/*.patch "$ROOT"/trusted/smoke/variants/*.patch; do
  name=$(basename "$p" .patch)
  mkdir -p "$1/variants/$name"
  cp -r "$ROOT/reference/firmware-${name%%_*}/src" "$1/variants/$name/"
  patch -s -d "$1/variants/$name" -p1 < "$p"
done
# the proof's plans
for level in 1 2; do
  for seed in $(seq 1 20) $(seq 50001 50020); do
    python3 -B "$ROOT/trusted/tools/gen_plan.py" --seed "$seed" --level "$level" --out "$1/plans/l${level}_s$seed.txt"
  done
done
