#!/bin/bash
# Put what a pod needs, and nothing else (the tree holds the owner's credential file), into DIR:
# the harness firmware, the reader model, tools and native driver/suite, the given harness files
# (firmware/ without the student's two sources and tests/), the smoke firmware, the tree's link.py
# (hub's as fallback) and the plans of seeds 1..10 and 50001..50003 of both levels.
#   stage.sh DIR
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY=${PYTHON:-$HOME/lab-sessions/venv/bin/python}
HUB=${ML_HUB:-$HOME/Renode_Lab_DT-factory/factory/plans/meterlink}
rm -rf "$1"
mkdir -p "$1/trusted/model" "$1/plans"
cp -r "$ROOT/firmware" "$1/"
cp -r "$ROOT/firmware" "$1/trusted/given"
rm -rf "$1/trusted/given/tests" "$1/trusted/given/src/ml_frame.c" "$1/trusted/given/src/meterlink.c"
cp -r "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/native" "$ROOT/trusted/smoke" "$1/trusted/"
cp -r "$ROOT/reference" "$ROOT/levels" "$1/"
if [ -f "$ROOT/trusted/model/link.py" ]; then
  cp "$ROOT/trusted/model/link.py" "$1/trusted/model/link.py"
else
  cp "$HUB/link.py" "$1/trusted/model/link.py"
fi
find "$1" -name __pycache__ -prune -exec rm -rf {} +
for level in 1 2; do
  for seed in $(seq 1 10) $(seq 50001 50003); do
    "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level "$level" --seed "$seed" --out "$1/plans/l${level}s$seed"
  done
done
for kind in m1 m2 m3; do
  "$PY" -B "$ROOT/trusted/tools/gen_probe.py" --kind "$kind" --out "$1/plans/probe-$kind"
done