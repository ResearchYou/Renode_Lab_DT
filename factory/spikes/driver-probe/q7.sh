#!/bin/bash
set -u
mkdir -p /workspace/output
cd /work/p
. /work/p/common.sh
mkbuild 7
/usr/bin/time -v timeout 300 renode --disable-xwt --console -e "include @/work/p/q7.resc" > /workspace/output/renode_q7.log 2> /workspace/output/time_q7.txt < /dev/null
echo "RENODE q7 rc=$?"
grep -E "Elapsed|Maximum resident" /workspace/output/time_q7.txt
echo "== UART q7"; cat /workspace/output/uart_q7.log 2>/dev/null
echo "== MODEL q7 lines=$(wc -l < /workspace/output/model_q7.log 2>/dev/null)"
head -3 /workspace/output/model_q7.log 2>/dev/null
tail -3 /workspace/output/model_q7.log 2>/dev/null
