#!/bin/bash
# Put what a pod needs (firmware, tools, model, smoke, Renode model, host suite, plans of seeds
# 1..3 of both levels, given of the graded build) into DIR.
#   stage.sh DIR
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY=${PYTHON:-$HOME/lab-sessions/venv/bin/python}
[ -e "$1" ] && { echo "stage.sh: $1 exists; name a new directory" >&2; exit 1; }
OUT=$1
mkdir -p "$OUT/trusted" "$OUT/plans"
cp -r "$ROOT/firmware" "$OUT/"
cp -r "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/model" "$ROOT/trusted/smoke" "$ROOT/trusted/native" "$OUT/trusted/"
# given/: what grade.py builds with the participant's three files
cp -r "$ROOT/firmware" "$OUT/trusted/given"
rm -rf "$OUT/trusted/given/src/rl_pure.c" "$OUT/trusted/given/src/rl_pure.h" \
       "$OUT/trusted/given/src/raillock.c" "$OUT/trusted/given/tests"
find "$OUT" -name __pycache__ -prune -exec rm -rf {} +
for level in 1 2; do
  for seed in 1 2 3; do
    "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level "$level" --seed "$seed" --out "$OUT/plans/l${level}s${seed}"
  done
done
