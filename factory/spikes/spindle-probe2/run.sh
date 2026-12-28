#!/bin/bash
# mt02, inside a pod: bash /work/p/run.sh ROW...  ROW = name:kind:seed:step_us:l_mh:DEFS
# DEFS are cmake -D words joined by commas or "-". One build per DEFS, one Renode run per row.
set -u
O=/workspace/output; P=/work/p; mkdir -p $O
for row in "$@"; do
  IFS=: read -r name kind seed step lmh defs <<< "$row"
  b=/tmp/b_$(echo "$defs" | tr -c 'A-Za-z0-9\n' '_')
  if [ ! -f $b/zephyr/zephyr.elf ]; then
    args=(); [ "$defs" = - ] || for d in ${defs//,/ }; do args+=("-D$d"); done
    west build -p always -b stm32f4_disco -d $b $P/fw -- "${args[@]}" > $O/build_$name.log 2>&1 \
      || { echo BUILD_FAIL $defs; tail -30 $O/build_$name.log; exit 1; }
  fi
  if [ -f $P/plans/$kind.plan ]; then cp $P/plans/$kind.plan $O/$name.plan
  else python3 -B $P/gen_plan.py $kind $seed $step $lmh > $O/$name.plan; fi
  secs=$(awk '$1=="end_us"{printf "%.6f", $2/1e6}' $O/$name.plan)
  cat > /tmp/$name.resc <<R
include @$P/MotorPlant.cs
logLevel 3
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
sysbus.nvic Frequency 168000000
machine LoadPlatformDescriptionFromString "plant: Miscellaneous.MotorPlant @ sysbus 0x50000000 { HallA -> gpioPortB@5; HallB -> gpioPortB@6; HallC -> gpioPortB@7; Over -> gpioPortB@8 }"
sysbus LoadELF @$b/zephyr/zephyr.elf
sysbus.plant LogPath "$O/$name.log"
sysbus.plant Plan "$O/$name.plan"
emulation SetGlobalSerialExecution true
emulation RunFor "00:00:$secs"
sysbus.plant Finish
quit
R
  /usr/bin/time -o $O/$name.time -f "wall=%es user=%Us sys=%Ss maxrss=%MkB" timeout ${LIMIT:-300} \
    renode --disable-xwt --console --plain -e "include @/tmp/$name.resc" < /dev/null > $O/$name.renode.log 2>&1
  rc=$?
  echo "== $row rc=$rc $(tail -1 $O/$name.time) lines=$(wc -l < $O/$name.log 2>/dev/null) md5=$(md5sum < $O/$name.log 2>/dev/null | cut -c1-12)"
  grep -a -E " INIT step| END" $O/$name.log | tail -2
  grep -a " S " $O/$name.log | awk 'BEGIN{p=0}{r=$4*9.5493; if($10>p)p=$10; last=r}END{printf "   rpm_end=%.0f ipk=%.2f\n", last, p}'
  grep -aE "error CS|\[ERROR\]" $O/$name.renode.log | head -4
done
