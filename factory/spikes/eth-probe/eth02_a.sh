#!/bin/bash
# Experiment A: fixed-link PHY, 2 virtual seconds.
set -u
cd /work/p
bash eth02_build.sh fixed-link.overlay server client || exit 1
grep -q 'ethernet-phy-fixed-link' /workspace/output/fw/server.zephyr.dts || { echo "NO_FIXED_LINK_NODE"; exit 1; }
python3 eth02_run.py a --cpu-budget 150 --timeout 170
