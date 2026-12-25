#!/bin/bash
# One pod: build all roles, smoke-test link/TCP, then all five measured variants and probe.
set -u
cd /work/p
mkdir -p /workspace/output
bash /work/p/build.sh server client noise || exit 1
python3 /work/p/runner.py short --timeout 35 --cpu-budget 30 || true
if grep -q "CLIENT connected" /workspace/output/short/client.log 2>/dev/null; then
  echo "SMOKE_OK"
else
  echo "SMOKE_FAIL"
  echo "--- server"; tail -20 /workspace/output/short/server.log 2>/dev/null
  echo "--- client"; tail -20 /workspace/output/short/client.log 2>/dev/null
  echo "--- renode tail"; tail -20 /workspace/output/short/renode.log 2>/dev/null
  exit 1
fi
rc=0
for v in two-a two-b q1ms; do
  python3 /work/p/runner.py "$v" --timeout 110 --cpu-budget 100 || rc=1
done
python3 /work/p/runner.py noise --timeout 150 --cpu-budget 140 || rc=1
python3 /work/p/runner.py disturb --timeout 110 --cpu-budget 100 || rc=1
bash /work/p/probe_capture.sh || true
exit $rc
