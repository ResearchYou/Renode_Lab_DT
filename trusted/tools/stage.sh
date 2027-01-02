#!/bin/bash
# Put what a pod needs (firmware, trusted model/tools/smoke/renode, plans of the given
# seeds and the policy cfg headers) into DIR.
#   stage.sh DIR [--level N --seeds A-B]
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY=${PYTHON:-$HOME/lab-sessions/venv/bin/python}
[ -e "$1" ] && { echo "stage.sh: $1 exists; name a new directory" >&2; exit 1; }
OUT=$1
LEVELS="1 2"
SEEDS="1 2 3"
if [ $# -gt 1 ]; then
  [ $# -eq 5 ] && [ "$2" = --level ] && [ "$4" = --seeds ] ||
    { echo "stage.sh: usage: stage.sh DIR [--level N --seeds A-B]" >&2; exit 1; }
  LEVELS=$3
  SEEDS=$(seq "${5%-*}" "${5#*-}")
fi
mkdir -p "$OUT/plans" "$OUT/trusted"
cp -r "$ROOT/firmware" "$OUT/"
cp -r "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/model" "$ROOT/trusted/native" \
      "$ROOT/trusted/smoke" "$OUT/trusted/"
# given/: what grade.py builds together with the participant's three files
cp -r "$ROOT/firmware" "$OUT/trusted/given"
rm -rf "$OUT/trusted/given/src/hc_pure.c" "$OUT/trusted/given/src/hc_pure.h" \
       "$OUT/trusted/given/src/heliocharge.c" "$OUT/trusted/given/tests"
find "$OUT" -name __pycache__ -prune -exec rm -rf {} +
export PYTHONDONTWRITEBYTECODE=1
for level in $LEVELS; do
  if [ "$level" = 1 ]; then
    PANELS="A B"
    ROWS="reference slowest_speed silent fixed_duty no_charge_limit off_at_limit_for_good"
  else
    PANELS="S L"
    ROWS="reference sweep_when_steady silent sweep_upper_half no_battery_protection duty_zero_enable_left restart_at_once"
  fi
  for seed in $SEEDS; do
    for panel in $PANELS; do
      "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level "$level" --seed "$seed" \
        --panel "$panel" --out "$OUT/plans/l${level}s${seed}_${panel}"
    done
  done
  for row in $ROWS; do
    "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level "$level" --row "$row" \
      --cfg-out "$OUT/plans/cfg_l${level}_${row}.h"
  done
done
