#!/bin/bash
# Put what a pod needs, and nothing else (the tree holds the owner's credential file), into DIR:
# the firmware, the bench, the tools, the smoke firmware, the model, the host suite, the given
# files of the graded build and the plans of level 1, seeds 1..5.
#   stage.sh DIR
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY=${PYTHON:-$HOME/lab-sessions/venv/bin/python}
[ -e "$1" ] && { echo "stage.sh: $1 exists; name a new directory" >&2; exit 1; }
mkdir -p "$1/trusted" "$1/plans"
cp -r "$ROOT/firmware" "$1/"
cp -r "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/smoke" \
      "$ROOT/trusted/model" "$ROOT/trusted/native" "$1/trusted/"
# given/: what grade.py builds with the participant's two files
cp -r "$ROOT/firmware" "$1/trusted/given"
rm -rf "$1/trusted/given/src/ps_pure.c" "$1/trusted/given/src/supervisor.c" "$1/trusted/given/tests"
find "$1" -name __pycache__ -prune -exec rm -rf {} +
for seed in 1 2 3 4 5; do
  "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level 1 --seed "$seed" --out "$1/plans/l1s$seed"
done
