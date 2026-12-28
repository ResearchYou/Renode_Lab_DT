#!/bin/bash
# Put what a pod needs, and nothing else (the tree holds the owner's credential file), into DIR:
# the harness firmware, the model, the tools and the plans of seeds 1..10 and the measurements.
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
  for seed in $(seq 1 10); do
    "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level "$level" --seed "$seed" --out "$1/plans/l${level}s$seed"
  done
done
"$PY" -B "$ROOT/trusted/tools/gen_measure_plans.py" "$1/plans"
