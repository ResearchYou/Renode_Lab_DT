#!/bin/bash
# Put what a pod needs, and nothing else (the tree holds the owner's credential file), into DIR:
# the firmware, the model, the tools, the smoke firmware, the references and their variants
# (in src/), plans of seeds 1..20 and 50001..50020 at both levels, and the measurement plans.
#   stage.sh DIR
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY=${PYTHON:-$HOME/lab-sessions/venv/bin/python}
rm -rf "$1"
mkdir -p "$1/trusted" "$1/plans"
cp -r "$ROOT/firmware" "$1/"
mkdir -p "$1/trusted/model"
cp "$ROOT/trusted/model/motor.py" "$1/trusted/model/"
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
  [ -d "$ROOT/reference/alternatives-l$level" ] || continue
  for d in "$ROOT/reference/alternatives-l$level"/*/; do
    [ -d "$d" ] || continue
    name="l${level}-$(basename "$d")"
    mkdir -p "$1/src/$name"
    cp "$ROOT/reference/firmware-l$level/src"/*.c "$1/src/$name/"
    cp "$d"/*.c "$1/src/$name/"
  done
  [ -d "$ROOT/trusted/smoke/on-a-limit/l$level" ] || continue
  for d in "$ROOT/trusted/smoke/on-a-limit/l$level"/*/; do
    [ -d "$d" ] || continue
    name="l${level}-$(basename "$d")"
    mkdir -p "$1/src/$name"
    cp "$ROOT/reference/firmware-l$level/src"/*.c "$1/src/$name/"
    cp "$d"/*.c "$1/src/$name/"
  done
  [ -d "$ROOT/trusted/smoke/wrong/l$level" ] || continue
  for p in "$ROOT/trusted/smoke/wrong/l$level"/*.patch; do
    [ -f "$p" ] || continue
    name="l${level}-$(basename "$p" .patch)"
    mkdir -p "$1/src/$name"
    cp "$ROOT/reference/firmware-l$level/src"/*.c "$1/src/$name/"
    patch -s -p1 -d "$1/src/$name" < "$p"
  done
done
chmod +x "$1/trusted/tools/run_cluster.sh" "$1/trusted/tools/run_memory.sh" 2>/dev/null || true
du -sh "$1"