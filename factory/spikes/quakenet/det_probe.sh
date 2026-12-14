#!/usr/bin/env bash
# Review probe: why is the 2-node row f not byte-identical? Three runs each of
# (A) as qn-sp3c ran it, (B) + SetGlobalSerialExecution, (C) + serial + fixed 2 kHz tick.
set -uo pipefail
mkdir -p /tmp/q && cp -r /work/qn/. /tmp/q/ && cd /tmp/q
build() {
  rm -rf /tmp/q/node_$1 && cp -r /tmp/q/node /tmp/q/node_$1
  [ -n "$2" ] && printf '%s\n' "$2" >> /tmp/q/node_$1/prj.conf
  ( cd /opt/zephyrproject/zephyr && west -q build -p always -b stm32f4_disco -d /tmp/q/b_$1 /tmp/q/node_$1 \
      -- -DDTC_OVERLAY_FILE=/tmp/q/node_$1/app.overlay > /tmp/q/b_$1.log 2>&1 ) || { echo "build $1 failed"; tail -20 /tmp/q/b_$1.log; exit 1; }
  grep -E '^CONFIG_(TICKLESS_KERNEL|SYS_CLOCK_TICKS_PER_SEC)=' /tmp/q/b_$1/zephyr/.config | tr '\n' ' '; echo
}
build tl ""
build tick $'CONFIG_TICKLESS_KERNEL=n\nCONFIG_SYS_CLOCK_TICKS_PER_SEC=2000'
for v in A B C; do
  for r in 1 2 3; do
    d=/tmp/q/out/$v$r; mkdir -p $d
    python3 gen_resc.py --experiment cost --row f --seconds 3 --out-dir $d > /dev/null
    resc=$(ls $d/*.resc)
    elf=/tmp/q/b_tl/zephyr/zephyr.elf; [ $v = C ] && elf=/tmp/q/b_tick/zephyr/zephyr.elf
    sed -i "s#/tmp/q/build/zephyr/zephyr.elf#$elf#" $resc
    # gen_resc.py now sets serial execution itself; variant A removes it again
    [ $v = A ] && sed -i '/SetGlobalSerialExecution/d' $resc
    s=$(date +%s.%N)
    timeout 400 renode --disable-xwt --console "$resc" > $d/console.log 2>&1; rc=$?
    e=$(date +%s.%N)
    echo "$v$r rc=$rc wall=$(echo "$e - $s" | bc) errs=$(grep -c 'error executing' $d/console.log) lines=$(cat $d/n*.log | wc -l) md5=$(cat $d/n0.log $d/n1.log | md5sum | cut -c1-12)"
  done
  head -3 /tmp/q/out/${v}1/n0.log | cut -c1-120
done
sed -n 1,4p /tmp/q/out/B1/*.resc
for v in A B C; do echo "== $v first difference n0 run1 vs run2"; diff /tmp/q/out/${v}1/n0.log /tmp/q/out/${v}2/n0.log | head -4; done
