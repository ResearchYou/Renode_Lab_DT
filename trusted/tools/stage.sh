#!/bin/bash
# Put what a pod needs, and nothing else (the tree holds the owner's credential file), into DIR:
# the harness firmware, the model, the tools, the plans of seeds 1..20 and 50001..50020 and of the
# measurements, and in src/ each level's reference (ref-l1, ref-l2) and one directory per patch
# on it (accepted, wrong and tolerated rows), named as the patch.
#   stage.sh DIR
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY=${PYTHON:-$HOME/lab-sessions/venv/bin/python}
rm -rf "$1"
mkdir -p "$1/trusted" "$1/plans"
cp -r "$ROOT/firmware" "$1/"
mkdir -p "$1/trusted/model"
cp "$ROOT/trusted/model/bus.py" "$1/trusted/model/"
cp -r "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/smoke" "$1/trusted/"
find "$1" -name __pycache__ -prune -exec rm -rf {} +
for level in 1 2; do
  for seed in $(seq 1 20) $(seq 50001 50020); do
    "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level "$level" --seed "$seed" --out "$1/plans/l${level}s$seed"
  done
done
"$PY" -B "$ROOT/trusted/tools/gen_measure_plans.py" "$1/plans"
for level in 1 2; do
  mkdir -p "$1/src/ref-l$level"
  cp "$ROOT/reference/firmware-l$level/src"/*.c "$1/src/ref-l$level/"
  for p in "$ROOT/reference/alternatives-l$level"/*.patch "$ROOT/trusted/smoke/wrong/l$level"/*.patch \
           "$ROOT/trusted/smoke/tolerated"/*.patch; do
    [ -f "$p" ] || continue
    case "$p" in */tolerated/*) [ "$level" = 2 ] || continue ;; esac
    name=$(basename "$p" .patch)
    mkdir -p "$1/src/$name"
    cp "$1/src/ref-l$level"/*.c "$1/src/$name/"
    patch -s -p1 -d "$1/src/$name" < "$p"
  done
done
