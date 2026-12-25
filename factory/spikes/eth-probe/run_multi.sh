#!/bin/bash
# run_multi.sh <group>   group: two | noise | all
set -u
group="${1:-two}"
cd /work/p
case "$group" in
  two)
    bash /work/p/build.sh server client || exit 1
    rc=0
    for v in two-a two-b q1ms; do
      python3 /work/p/runner.py "$v" --timeout 750 --cpu-budget 600 || rc=1
    done
    bash /work/p/probe_capture.sh || true
    exit $rc
    ;;
  noise)
    bash /work/p/build.sh server client noise || exit 1
    rc=0
    python3 /work/p/runner.py noise --timeout 1200 --cpu-budget 900 || rc=1
    python3 /work/p/runner.py disturb --timeout 750 --cpu-budget 600 || rc=1
    exit $rc
    ;;
  all)
    bash /work/p/build.sh server client noise || exit 1
    rc=0
    for v in two-a two-b q1ms; do
      python3 /work/p/runner.py "$v" --timeout 750 --cpu-budget 600 || rc=1
    done
    python3 /work/p/runner.py noise --timeout 1200 --cpu-budget 900 || rc=1
    python3 /work/p/runner.py disturb --timeout 750 --cpu-budget 600 || rc=1
    exit $rc
    ;;
  *) echo "unknown group $group"; exit 2 ;;
esac
