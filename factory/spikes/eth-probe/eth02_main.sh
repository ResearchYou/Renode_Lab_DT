#!/bin/bash
# The measurements: five 30 virtual second variants in one pod, each its own Renode process.
set -u
cd /work/p
bash eth02_build.sh fixed-link.overlay server client noise || exit 1
run() { # name, extra runner flags
  name=$1
  shift
  python3 eth02_run.py "$name" --capture --slice 0.5 --slices 60 --cpu-budget 300 --timeout 360 "$@" \
    || echo "RUNNER_FAIL $name"
}
run two-a
run two-b
run q1ms --quantum 0.001
run noise --machines server,client,noise
run disturb --disturb-slice 20 --disturb-slices 1
python3 eth02_analyze.py /workspace/output two-a two-b q1ms noise disturb
