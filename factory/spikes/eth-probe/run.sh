#!/bin/bash
# run.sh <variant>  builds needed roles, then runs one Renode variant.
set -u
v="${1:-short}"
cd /work/p
case "$v" in
  short|short-dist|two-a|two-b|q1ms|noserial|disturb) roles="server client" ;;
  noise) roles="server client noise" ;;
  *) echo "unknown variant $v"; exit 2 ;;
esac
bash /work/p/build.sh $roles || exit 1
if [ "$v" = "short" ] || [ "$v" = "short-dist" ]; then
  python3 /work/p/runner.py "$v" --timeout 180 --cpu-budget 150
else
  python3 /work/p/runner.py "$v" --timeout 1100 --cpu-budget 850
fi
rc=$?
if [ "$v" = "two-b" ]; then
  bash /work/p/probe_capture.sh || true
fi
exit $rc
