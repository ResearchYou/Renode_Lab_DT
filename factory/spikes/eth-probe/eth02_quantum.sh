#!/bin/bash
# Do the firmware clocks follow master time at other quanta? 4 virtual seconds each.
# Also collects the ELFs without debug info, for the no-build runs (eth02_cost.sh).
set -u
cd /work/p
bash eth02_build.sh fixed-link.overlay server client noise || exit 1
strip=$(find /opt/zephyr-sdk* -name 'arm-zephyr-eabi-strip' | head -1)
for role in server client noise; do
  "$strip" --strip-debug -o /workspace/output/fw/$role.elf /workspace/build/$role/zephyr/zephyr.elf
done
run() { # name, quantum in seconds, machine order
  python3 eth02_run.py "$1" --quantum "$2" --machines "$3" --capture --slice 0.5 --slices 8 \
    --cpu-budget 100 --timeout 120 > /dev/null || echo "RUNNER_FAIL $1"
  d=/workspace/output/$1
  # first captured SYN: client>server TCP, flags byte 0x02
  syn=$(awk '!/^#/ && substr($3,25,4)=="0800" && substr($3,95,2)=="02" {print $1; exit}' $d/frames.txt)
  echo "== $1 quantum=$2 order=$3 first_SYN_master=$syn"
  grep -E "connected|progress n=100 " $d/client.log
  grep -E "accepted|progress n=100 " $d/server.log
}
run q100us 0.0001 server,client
run q500us 0.0005 server,client
run q1ms-swap 0.001 client,server
run q2ms 0.002 server,client
