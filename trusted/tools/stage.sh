#!/bin/bash
# Put what a pod needs, and nothing else (the tree holds the owner's credential file), into DIR:
# the firmware, the bench, the tools, the smoke firmware, the model, the host suite, the given
# files of the graded build, the references, the levels and the plans: of level 1, seeds 1..5, or
# of what --level and --seeds name (the pair may be repeated).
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
[ ${#plans[@]} -gt 0 ] || plans=("1 1 5")
set -- "$OUT"
mkdir -p "$1/trusted" "$1/plans"
cp -r "$ROOT/firmware" "$ROOT/reference" "$ROOT/levels" "$1/"
cp -r "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/smoke" \
      "$ROOT/trusted/model" "$ROOT/trusted/native" "$1/trusted/"
# given/: what grade.py builds with the participant's two files
cp -r "$ROOT/firmware" "$1/trusted/given"
rm -rf "$1/trusted/given/src/ps_pure.c" "$1/trusted/given/src/supervisor.c" "$1/trusted/given/tests"
find "$1" -name __pycache__ -prune -exec rm -rf {} +
for plan in "${plans[@]}"; do
  read -r level first last <<< "$plan"
  for seed in $(seq "$first" "$last"); do
    "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level "$level" --seed "$seed" --out "$1/plans/l${level}s$seed"
  done
done
