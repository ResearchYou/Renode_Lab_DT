#!/bin/bash
# Put what a pod needs, and nothing else (the tree holds the owner's credential file), into DIR:
# the firmware, the bench, the tools, the model, the smoke firmware and the plans of both levels,
# seeds 1..5.
#   stage.sh DIR
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY=${PYTHON:-$HOME/lab-sessions/venv/bin/python}
[ -e "$1" ] && { echo "stage.sh: $1 exists; name a new directory" >&2; exit 1; }
mkdir -p "$1/trusted" "$1/plans"
cp -r "$ROOT/firmware" "$1/"
cp -r "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/smoke" "$ROOT/trusted/model" "$ROOT/trusted/native" "$1/trusted/"
rm -rf "$1"/trusted/*/__pycache__
for seed in 1 2 3 4 5; do
  for level in 1 2; do
    "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level "$level" --seed "$seed" --out "$1/plans/l${level}s$seed"
  done
done
