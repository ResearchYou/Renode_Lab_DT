#!/usr/bin/env bash
# Base image smoke test: toolchains present, Zephyr builds for two boards, Renode boots them.
#   ./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware factory/base/smoke \
#     --firmware-path /smoke --cpu 4 --mem 4Gi --id base-smoke --cmd 'bash /smoke/smoke.sh'
set -euo pipefail
out=/tmp/smoke; mkdir -p "$out"
t() { date +%s.%N; }
since() { awk -v a="$1" -v b="$(t)" 'BEGIN{printf "%.1f", b-a}'; }

echo "== versions"
renode --version | head -1
arm-none-eabi-gcc --version | head -1
west --version
python3 -c 'import labkit; print("labkit", labkit.__version__)'

build_and_boot() {  # board repl uart expect
    local board=$1 repl=$2 uart=$3 expect=$4 s name
    name=${board//\//_}
    s=$(t)
    west -q build -p always -b "$board" -d "$out/$name" "$ZEPHYR_BASE/samples/hello_world" >"$out/$name-build.log" 2>&1 \
        || { tail -30 "$out/$name-build.log"; return 1; }
    echo "SMOKE build board=$board seconds=$(since "$s") elf_bytes=$(stat -c %s "$out/$name/zephyr/zephyr.elf")"
    cat >"$out/$name.resc" <<RESC
mach create "$name"
machine LoadPlatformDescription @$repl
sysbus LoadELF @$out/$name/zephyr/zephyr.elf
sysbus.$uart CreateFileBackend @$out/$name-uart.log true
emulation RunFor "00:00:02.000000"
quit
RESC
    s=$(t)
    timeout 120 renode --disable-xwt --console "$out/$name.resc" >"$out/$name-renode.log" 2>&1 || true
    echo "SMOKE renode board=$board seconds=$(since "$s") virtual_seconds=2"
    if grep -q "$expect" "$out/$name-uart.log"; then
        echo "SMOKE ok board=$board uart=\"$(grep -m1 "$expect" "$out/$name-uart.log" | tr -d '\r')\""
    else
        echo "SMOKE FAIL board=$board: '$expect' not on $uart"; tail -20 "$out/$name-renode.log"; return 1
    fi
}

build_and_boot stm32f4_disco platforms/boards/stm32f4_discovery-kit.repl usart2 "Hello World"
build_and_boot nrf52840dk/nrf52840 platforms/cpus/nrf52840.repl uart0 "Hello World"
echo "SMOKE all-ok"
