#!/bin/bash
# 2 virtual seconds, three machines, frame capture hook; decodes a fault if one appears.
set -u
cd /work/p
bash eth02_build.sh fixed-link.overlay server client noise || exit 1
python3 eth02_run.py s --machines server,client,noise --capture --cpu-budget 150 --timeout 170
a2l=$(find /opt/zephyr-sdk* -name 'arm-zephyr-eabi-addr2line' | head -1)
for role in server client noise; do
  log=/workspace/output/s/$role.log
  grep -q 'FAULT' $log || continue
  echo "== FAULT in $role"
  grep -A8 'FAULT' $log
  for a in $(grep -o -E '(pc\)|r14/lr): +0x[0-9a-f]+' $log | grep -o '0x[0-9a-f]*'); do
    "$a2l" -f -e /workspace/build/$role/zephyr/zephyr.elf $a
  done
done
echo "== frames.txt"
wc -l /workspace/output/s/frames.txt
head -c 1500 /workspace/output/s/frames.txt; echo
grep -i -m5 -E "there was an error|exception|traceback|capture" /workspace/output/s/renode.log
