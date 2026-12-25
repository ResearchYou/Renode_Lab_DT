#!/bin/bash
set -u
cd /work/p
mkdir -p /workspace/output
python3 /work/p/fixed_setup.py > /workspace/output/fixed-setup.log 2>&1 || { cat /workspace/output/fixed-setup.log; exit 1; }
OVERLAY_DIR=/workspace/ovl bash /work/p/build.sh server client noise || { cat /workspace/output/fixed-setup.log; exit 1; }
cat /workspace/output/fixed-setup.log
python3 /work/p/runner.py short --timeout 35 --cpu-budget 30 || true
if grep -q "CLIENT connected" /workspace/output/short/client.log 2>/dev/null; then
  echo "SMOKE_OK"
else
  echo "SMOKE_FAIL"
  tail -20 /workspace/output/short/server.log 2>/dev/null
  tail -20 /workspace/output/short/client.log 2>/dev/null
  tail -20 /workspace/output/short/renode.log 2>/dev/null
  exit 1
fi
python3 /work/p/runner.py two-a --timeout 60 --cpu-budget 55 || true
python3 /work/p/runner.py disturb --timeout 60 --cpu-budget 55 || true
