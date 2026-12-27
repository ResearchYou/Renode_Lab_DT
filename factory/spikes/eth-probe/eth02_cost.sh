#!/bin/bash
# eth02_cost.sh <machines>  -> one 30 virtual second run with no build in the pod, so that
# metrics.json (cmd_seconds, memory_peak_bytes) measures Renode alone.
# Upload directory: eth02_run.py, eth02_cost.sh, platform/ and fw/<role>/zephyr/zephyr.elf, the ELFs
# being output/fw/<role>.elf of a run of eth02_quantum.sh.
set -u
cd /work/p
python3 eth02_run.py cost --fw /work/p/fw --machines "$1" --capture --slice 0.5 --slices 60 \
  --cpu-budget 250 --timeout 280
