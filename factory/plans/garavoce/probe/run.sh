#!/bin/bash
# GaraVoce feasibility probe: run inside the base image with this directory at /work/t.
cd /work/t || exit 1
echo "== DMA/I2S/codec models named in the platform files and in the Renode install"
grep -rhoE '(DMA|I2S|Sound|Audio)\.[A-Za-z0-9_]+' /opt/renode/platforms | sort | uniq -c
grep -n -i 'dma\|i2s' /opt/renode/platforms/cpus/stm32f4.repl | head
ls -d /opt/zephyrproject/modules/lib/cmsis-dsp /opt/zephyrproject/modules/hal/cmsis* 2>&1
for v in q15 float chain; do
  west build -p always -b stm32f4_disco -d /tmp/$v fw -- -DUSE_FLOAT=$([ $v = float ] && echo 1 || echo 0) -DCHAIN=$([ $v = chain ] && echo 1 || echo 0) > /tmp/$v.log 2>&1 || { tail -30 /tmp/$v.log; exit 1; }
done
# variant, MIPS, 1 = let virtual time run ahead of real time
for c in "q15 16 0" "q15 16 1" "float 16 1" "chain 16 1"; do
  set -- $c
  cat > /tmp/r.resc <<R
include @/work/t/ProbeCodec.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "codec: Miscellaneous.ProbeCodec @ sysbus 0x50000000 { IRQ -> nvic@62 }"
sysbus.nvic Frequency 168000000
sysbus.cpu PerformanceInMips $2
sysbus.codec OutPath "/tmp/$1-$2.log"
sysbus LoadELF @/tmp/$1/zephyr/zephyr.elf
emulation SetGlobalSerialExecution true
$([ $3 = 1 ] && echo "emulation SetGlobalAdvanceImmediately true")
emulation RunFor "00:00:16.000000"
sysbus.codec Peak
quit
R
  s=$(date +%s.%N)
  timeout 200 renode --disable-xwt --console --plain -e "include @/tmp/r.resc" > /tmp/r.log 2>&1 < /dev/null
  echo "== $1 at $2 MIPS advance=$3 rc=$? wall=$(echo "$(date +%s.%N) - $s" | bc) halves=$(wc -l < /tmp/$1-$2.log)"
  grep -iE 'error|exception|no such' /tmp/r.log | sort | uniq -c | head -8
  tail -3 /tmp/r.log; sed -n '1,3p;300,304p' /tmp/$1-$2.log
  awk '{split($2,a,"=");split($3,b,"=");if(NR>2){if(a[2]>m)m=a[2];if(!n||a[2]<n)n=a[2];if(b[2]>q)q=b[2];if(!p||b[2]<p)p=b[2]}}END{print "us min/max",n,m,"instr min/max",p,q}' /tmp/$1-$2.log
done
