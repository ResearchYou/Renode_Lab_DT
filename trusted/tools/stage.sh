#!/bin/bash
# Put what a pod needs (firmware, bench, renode, tools, model, smoke, plans) into DIR.
#   stage.sh DIR "level:seed[:stall_us]" ... [--level N --seeds A-B] ...
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY=${PYTHON:-$HOME/lab-sessions/venv/bin/python}
OUT=$1
shift
[ -e "$OUT" ] && { echo "stage.sh: $OUT exists; name a new directory" >&2; exit 1; }
mkdir -p "$OUT/trusted" "$OUT/plans"
cp -r "$ROOT/firmware" "$ROOT/reference" "$ROOT/levels" "$OUT/"
cp -r "$ROOT/trusted/bench" "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/model" \
      "$ROOT/trusted/native" "$ROOT/trusted/smoke" "$OUT/trusted/"
# given/: what grade.py builds with the participant's three files
cp -r "$ROOT/firmware" "$OUT/trusted/given"
rm -rf "$OUT/trusted/given/src/sg_pure.c" "$OUT/trusted/given/src/sg_pure.h" \
       "$OUT/trusted/given/src/server.c" "$OUT/trusted/given/tests"
find "$OUT" -name __pycache__ -prune -exec rm -rf {} +
# --level N --seeds A-B stands for the specs N:A ... N:B
specs=()
while [ $# -gt 0 ]; do
  if [ "$1" = --level ]; then
    [ "${3:-}" = --seeds ] || { echo "stage.sh: --level N --seeds A-B" >&2; exit 2; }
    for seed in $(seq "${4%-*}" "${4#*-}"); do specs+=("$2:$seed"); done
    shift 4
  else
    specs+=("$1")
    shift
  fi
done
for spec in "${specs[@]}"; do
  IFS=: read -r level seed stall <<< "$spec"
  "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level "$level" --seed "$seed" \
    --stall-us "${stall:-0}" --out "$OUT/plans/l${level}s${seed}${stall:+-x}.bin"
done
