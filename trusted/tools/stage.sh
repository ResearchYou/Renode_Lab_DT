#!/bin/bash
# Put what a pod needs (firmware, references, level starters, bench, tools, model, smoke, given of
# the graded build, plans) into DIR. Plans: seeds 1..3 of both levels, or one level's seeds A..B.
#   stage.sh DIR [--level N --seeds A-B]
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY=${PYTHON:-$HOME/lab-sessions/venv/bin/python}
[ -e "$1" ] && { echo "stage.sh: $1 exists; name a new directory" >&2; exit 1; }
OUT=$1
shift
LEVELS="1 2"
FIRST=1
LAST=3
if [ $# -gt 0 ]; then
  [ $# -eq 4 ] && [ "$1" = --level ] && [ "$3" = --seeds ] ||
    { echo "usage: stage.sh DIR [--level N --seeds A-B]" >&2; exit 1; }
  LEVELS=$2
  FIRST=${4%-*}
  LAST=${4#*-}
fi
mkdir -p "$OUT/trusted" "$OUT/plans"
cp -r "$ROOT/firmware" "$OUT/"
cp -r "$ROOT/reference" "$ROOT/levels" "$OUT/"
cp -r "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/model" "$ROOT/trusted/smoke" "$ROOT/trusted/native" "$OUT/trusted/"
# given/: what grade.py builds with the participant's three files
cp -r "$ROOT/firmware" "$OUT/trusted/given"
rm -rf "$OUT/trusted/given/src/ss_pure.c" "$OUT/trusted/given/src/ss_pure.h" \
       "$OUT/trusted/given/src/slidestage.c" "$OUT/trusted/given/tests"
find "$OUT" -name __pycache__ -prune -exec rm -rf {} +
for level in $LEVELS; do
  for ((seed = FIRST; seed <= LAST; seed++)); do
    "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level "$level" --seed "$seed" --out "$OUT/plans/l${level}s${seed}"
  done
done
