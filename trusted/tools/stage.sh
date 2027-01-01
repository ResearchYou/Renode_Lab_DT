#!/bin/bash
# Put what a pod needs (firmware, bench, renode, tools, model, smoke, plans) into DIR.
#   stage.sh DIR "level:seed[:stall_us]" ...
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY=${PYTHON:-$HOME/lab-sessions/venv/bin/python}
OUT=$1
shift
[ -e "$OUT" ] && { echo "stage.sh: $OUT exists; name a new directory" >&2; exit 1; }
mkdir -p "$OUT/trusted" "$OUT/plans"
cp -r "$ROOT/firmware" "$OUT/"
cp -r "$ROOT/trusted/bench" "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/model" \
      "$ROOT/trusted/native" "$ROOT/trusted/smoke" "$OUT/trusted/"
# given/: what grade.py builds with the participant's three files
cp -r "$ROOT/firmware" "$OUT/trusted/given"
rm -rf "$OUT/trusted/given/src/sg_pure.c" "$OUT/trusted/given/src/sg_pure.h" \
       "$OUT/trusted/given/src/server.c" "$OUT/trusted/given/tests"
find "$OUT" -name __pycache__ -prune -exec rm -rf {} +
for spec in "$@"; do
  IFS=: read -r level seed stall <<< "$spec"
  "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level "$level" --seed "$seed" \
    --stall-us "${stall:-0}" --out "$OUT/plans/l${level}s${seed}${stall:+-x}.bin"
done
