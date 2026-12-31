#!/bin/bash
# Put what a pod needs, and nothing else (the tree holds the owner's credential file), into DIR:
# the firmware, the bench, the tools, the model, the smoke firmware, the given files of the
# graded build, the references, the levels and the plans: of both levels, seeds 1..5, or of what
# --level and --seeds name (the pair may be repeated).
#   stage.sh DIR [--level N --seeds A-B]...
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY=${PYTHON:-$HOME/lab-sessions/venv/bin/python}
[ -e "$1" ] && { echo "stage.sh: $1 exists; name a new directory" >&2; exit 1; }
OUT=$1
shift
plans=()
while [ $# -gt 0 ]; do
  [ "$1" = --level ] && [ "${3:-}" = --seeds ] && [ $# -ge 4 ] || {
    echo "stage.sh: usage: stage.sh DIR [--level N --seeds A-B]..." >&2; exit 2; }
  plans+=("$2 ${4%-*} ${4#*-}")
  shift 4
done
[ ${#plans[@]} -gt 0 ] || plans=("1 1 5" "2 1 5")
mkdir -p "$OUT/trusted" "$OUT/plans"
cp -r "$ROOT/firmware" "$OUT/"
cp -r "$ROOT/reference" "$ROOT/levels" "$OUT/"
cp -r "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/smoke" "$ROOT/trusted/model" "$ROOT/trusted/native" "$OUT/trusted/"
# given/: what grade.py builds with the participant's four files
cp -r "$ROOT/firmware" "$OUT/trusted/given"
rm -rf "$OUT/trusted/given/src/cl_pure.c" "$OUT/trusted/given/src/cl_flash.c" \
       "$OUT/trusted/given/src/cl_flash.h" "$OUT/trusted/given/src/cl_ftl.c" "$OUT/trusted/given/tests"
find "$OUT" -name __pycache__ -prune -exec rm -rf {} +
for plan in "${plans[@]}"; do
  read -r level first last <<< "$plan"
  for seed in $(seq "$first" "$last"); do
    "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level "$level" --seed "$seed" --out "$OUT/plans/l${level}s$seed"
  done
done
