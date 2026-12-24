#!/usr/bin/env bash
# Measurement batch for task hc-01b2, run by `bash measure.sh`. Each run gets its own WORK.
set -uo pipefail
cd /work/trusted

if [ "${QUICK:-0}" = 1 ]; then
    echo "##### Q quantum 10 us, floor delay, 60 s cap"
    CPU_BUDGET_S=50 RENODE_TIMEOUT_S=60 bash one.sh /tmp/q1 FAKEFC_DELAY_US=0 QUANTUM=0.00001
    exit 0
fi

echo "##### M1 floor FAKEFC_DELAY_US=0 quantum 100 us"
bash one.sh /tmp/h1 FAKEFC_DELAY_US=0

echo "##### M2/M5 default 300 us quantum 100 us, run a"
bash one.sh /tmp/h2 FAKEFC_DELAY_US=300

echo "##### M5 default 300 us quantum 100 us, run b"
bash one.sh /tmp/h3 FAKEFC_DELAY_US=300

echo "##### M5 diff of the two default evidence logs"
diff /tmp/h2/out/bc-evidence.log /tmp/h3/out/bc-evidence.log && echo "(diff empty)"

echo "##### M3/M4 quantum 10 us, floor delay"
CPU_BUDGET_S=100 RENODE_TIMEOUT_S=120 bash one.sh /tmp/h4 FAKEFC_DELAY_US=0 QUANTUM=0.00001

echo "##### M4 quantum 10 us, default delay"
CPU_BUDGET_S=100 RENODE_TIMEOUT_S=120 bash one.sh /tmp/h5 FAKEFC_DELAY_US=300 QUANTUM=0.00001