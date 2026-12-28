#!/bin/bash
# mt01, inside a pod: bash /work/p/run.sh ROW...   ROW = name:kind:seed:step_us:DEFS
# DEFS are cmake -D words joined by commas (WRONG=3, DESIGN=1, Q1=1, SLOW_US=100) or "-".
# One build per distinct DEFS, then one Renode run per row, each with a wall timeout by pid (timeout(1)).
set -u
O=/workspace/output; P=/work/p; mkdir -p $O
for row in "$@"; do
  IFS=: read -r name kind seed step defs <<< "$row"
  b=/tmp/b_$(echo "$defs" | tr -c 'A-Za-z0-9\n' '_')
  if [ ! -f $b/zephyr/zephyr.elf ]; then
    args=(); [ "$defs" = - ] || for d in ${defs//,/ }; do args+=("-D$d"); done
    west build -p always -b stm32f4_disco -d $b $P/fw -- "${args[@]}" > $O/build_$name.log 2>&1 \
      || { echo BUILD_FAIL $defs; tail -30 $O/build_$name.log; exit 1; }
    echo BUILD_OK $defs
  fi
  python3 -B $P/gen_plan.py $kind $seed $step > $O/$name.plan
  secs=$(awk '$1=="end_us"{printf "%.6f", $2/1e6}' $O/$name.plan)
  cat > /tmp/$name.resc <<R
include @$P/MotorPlant.cs
logLevel 3
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
sysbus.nvic Frequency 168000000
machine LoadPlatformDescriptionFromString "plant: Miscellaneous.MotorPlant @ sysbus 0x50000000 { HallA -> gpioPortB@5; HallB -> gpioPortB@6; HallC -> gpioPortB@7 }"
sysbus LoadELF @$b/zephyr/zephyr.elf
sysbus.plant LogPath "$O/$name.log"
sysbus.plant Plan "$O/$name.plan"
emulation SetGlobalSerialExecution true
emulation RunFor "00:00:$secs"
sysbus.plant Finish
quit
R
  /usr/bin/time -o $O/$name.time -f "wall=%es user=%Us sys=%Ss maxrss=%MkB" timeout ${LIMIT:-400} \
    renode --disable-xwt --console --plain -e "include @/tmp/$name.resc" < /dev/null > $O/$name.renode.log 2>&1
  rc=$?
  echo "== $row rc=$rc $(tail -1 $O/$name.time) lines=$(wc -l < $O/$name.log 2>/dev/null) md5=$(md5sum < $O/$name.log 2>/dev/null | cut -c1-12)"
  grep -a -E " INIT| END" $O/$name.log
  grep -aE "error CS|\[ERROR\]|timer1|TIM1" $O/$name.renode.log | head -6
done
