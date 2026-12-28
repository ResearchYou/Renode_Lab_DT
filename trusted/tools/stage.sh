#!/bin/bash
# Put what a pod needs, and nothing else (the tree holds the owner's credential file), into DIR:
# the firmware, the model, the tools, the smoke firmware, plans of seeds 1..20 and
# 50001..50020 at both levels, and the step-1 measurement plans.
#   stage.sh DIR
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY=${PYTHON:-$HOME/lab-sessions/venv/bin/python}
rm -rf "$1"
mkdir -p "$1/trusted" "$1/plans"
cp -r "$ROOT/firmware" "$1/"
cp -r "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/smoke" "$1/trusted/"
find "$1" -name __pycache__ -prune -exec rm -rf {} +
for level in 1 2; do
  for seed in $(seq 1 20) $(seq 50001 50020); do
    "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level "$level" --seed "$seed" --out "$1/plans/l${level}s$seed"
  done
done
"$PY" -B "$ROOT/trusted/tools/gen_measure_plans.py" "$1/plans"
chmod +x "$1/trusted/tools/run_cluster.sh" "$1/trusted/tools/run_memory.sh" 2>/dev/null || true
du -sh "$1"