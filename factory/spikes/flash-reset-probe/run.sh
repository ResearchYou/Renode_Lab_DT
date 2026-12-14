#!/usr/bin/env bash
set -uo pipefail
cp -r /work/p /tmp/p && cd /tmp/p
west build -p always -b stm32f4_disco -d /tmp/b app > /tmp/b.log 2>&1 || { grep -E "error" /tmp/b.log | head; tail -20 /tmp/b.log; exit 1; }
ELF=/tmp/b/zephyr/zephyr.elf
run_mode() { # name, reset command(s), extra setup line
  local name="$1" cmd="$2" setup="$3"
  {
    echo 'mach create "n0"'
    echo 'machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl'
    echo 'sysbus.nvic Frequency 168000000'
    [ -n "$setup" ] && echo "$setup"
    echo "sysbus LoadELF @$ELF"
    echo 'sysbus.usart2 CreateFileBackend @/tmp/con.log true'
    echo 'emulation RunFor "00:00:00.300000"'
    for i in 1 2; do echo "echo \"PROBE reset $i\""; echo "$cmd"; echo 'emulation RunFor "00:00:00.300000"'; done
    echo 'echo "PROBE peek"'
    for a in 0x080E0000 0x080E0004 0x080E0010 0x08000000 0x08000004; do echo "sysbus ReadDoubleWord $a"; done
    echo quit
  } > /tmp/r.resc
  rm -f /tmp/con.log
  timeout 120 renode --disable-xwt --console -e "include @/tmp/r.resc" < /dev/null > /tmp/out.txt 2>&1
  echo "=== $name rc=$?"
  grep -E "^FP (boots_before|readback|erase|zero|restore|ram)" /tmp/con.log
  sed 's/\x1b\[[0-9;]*m//g' /tmp/out.txt | grep -E "PROBE|^0x|ERROR" | tr '\n' ' '; echo
}
run_mode "cpu Reset" "cpu Reset" ""

run_mode "machine Reset + reset macro LoadELF + nvic" "machine Reset" "macro reset \"sysbus LoadELF @$ELF; sysbus.nvic Frequency 168000000\""

