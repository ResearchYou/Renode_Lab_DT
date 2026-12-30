#!/bin/bash
# Put what a pod needs, and nothing else (the tree holds the owner's credential file), into DIR:
# the harness firmware, the plant model, tools and smoke firmware, a copy of the hub's panel.py
# and the plans of seeds 1..10 of both levels.
#   stage.sh DIR
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY=${PYTHON:-$HOME/lab-sessions/venv/bin/python}
HUB=${MP_HUB:-$HOME/Renode_Lab_DT-factory/factory/plans/medpanel}
rm -rf "$1"
mkdir -p "$1/trusted/model" "$1/plans"
cp -r "$ROOT/firmware" "$1/"
cp -r "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/smoke" "$1/trusted/"
if [ -f "$ROOT/trusted/model/panel.py" ]; then
  cp "$ROOT/trusted/model/panel.py" "$1/trusted/model/panel.py"
else
  cp "$HUB/panel.py" "$1/trusted/model/panel.py"
fi
find "$1" -name __pycache__ -prune -exec rm -rf {} +
for level in 1 2; do
  for seed in $(seq 1 10); do
    "$PY" -B "$ROOT/trusted/tools/gen_plan.py" --level "$level" --seed "$seed" --out "$1/plans/l${level}s$seed"
  done
done
for kind in m1 m2 m3 m4 m5; do
  "$PY" -B "$ROOT/trusted/tools/gen_probe.py" --kind "$kind" --out "$1/plans/probe_$kind"
done
