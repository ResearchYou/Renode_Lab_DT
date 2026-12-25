#!/bin/bash
# What does the client's MAC send while it is disconnected? 12 virtual seconds in 50 ms slices,
# disconnected from 10.0 to 10.5 s, client MAC accesses logged from 10.0 to 10.65 s.
# No build: upload directory as for eth02_cost.sh.
set -u
cd /work/p
python3 eth02_run.py retx --fw /work/p/fw --capture --slice 0.05 --slices 240 --disturb-slice 200 \
  --disturb-slices 10 --trace client --trace-from 200 --trace-slices 13 --cpu-budget 150 --timeout 180
d=/workspace/output/retx
echo "== kinds of client MAC writes while traced"
grep 'client/ethernet: .*Write' $d/renode.log | sed 's/.*Write[A-Za-z0-9]* to/write to/; s/, value.*//' | sort | uniq -c
echo "== transmit poll demands (offset 0x1004) per 50 ms slice"
awk '/eth02-slice/ {s=$NF} /client\/ethernet: .*Write.* to 0x1004/ {n[s]++} /eth02-slice/ {seen[s]=1}
     END {for (i=200; i<213; i++) printf "slice %d t=%.2f..%.2f s: %d\n", i, i*0.05, (i+1)*0.05, n[i]}' $d/renode.log
grep -m4 -i -E "eth02-slice|error" $d/renode.log
