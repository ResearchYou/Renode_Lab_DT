#!/bin/bash
# PinVault feasibility probe: run inside the base image with this directory at /work/t.
cd /work/t || exit 1
R=/opt/renode/platforms/cpus/nrf52840.repl
echo "== nrf52840.repl"; grep -nE '^[a-zA-Z0-9_]+: ' $R; grep -n -i -A4 'nvmc\|flash\|^cpu' $R | head -50
west build -p always -b nrf52840dk/nrf52840 -d /tmp/b fw > /tmp/b.log 2>&1 || { tail -30 /tmp/b.log; exit 1; }
run() { # name cut-at-result cut-at-program seconds advance
  cat > /tmp/$1.resc <<S
include @/work/t/ProbeLock.cs
mach create "n0"
machine LoadPlatformDescription @platforms/cpus/nrf52840.repl
machine LoadPlatformDescriptionFromString "lock: Miscellaneous.ProbeLock @ sysbus 0x50030000 { IRQ -> nvic@45 }"
sysbus.lock OutPath "/tmp/$1.log"
sysbus.lock CutAt $2
sysbus.lock CutAtProgram $3
sysbus.uart0 CreateFileBackend @/tmp/$1.uart true
macro reset "sysbus LoadELF @/tmp/b/zephyr/zephyr.elf"
runMacro \$reset
$([ "$5" = 1 ] && echo 'emulation SetGlobalAdvanceImmediately true')
emulation RunFor "00:$4"
quit
S
  s=$(date +%s.%N)
  timeout 200 renode --disable-xwt --console --plain -e "include @/tmp/$1.resc" > /tmp/$1.out 2>&1 < /dev/null
  echo "== $1 rc=$? wall=$(echo "$(date +%s.%N) - $s" | bc) entries=$(grep -c ^entry /tmp/$1.log) md5=$(md5sum < /tmp/$1.log)"
  grep -iE 'error|exception|no such' /tmp/$1.out | head -8
  cat /tmp/$1.uart; grep -vE '^entry' /tmp/$1.log
}
summary() { awk '/^entry/{split($2,m,"=");split($3,g,"=");split($4,a,"=");split($5,b,"=");k="mode="m[2]" good="g[2]" irq/read instr="a[2]"/"b[2];c[k]++}END{for(k in c)print k, "x" c[k]}' $1 | sort; }
run paced 0 0 01:00.0 0
run fast 0 0 01:00.0 1
summary /tmp/fast.log
run cutresult 60 0 00:03.0 1
run cutprogram 0 60 00:03.0 1
grep -E '^entry=(59|60|61|62) ' /tmp/cutresult.log /tmp/cutprogram.log
run hour 0 0 10:00.0 1
