#!/bin/bash
# Step 2 pod: build the measuring firmware once, fly each mode twice (cmp).
set -u
WORK=${SS_WORK:-/work}
OUT=/workspace/output
BUILD=/tmp/lat_build
mkdir -p "$OUT"
cd "$WORK" || exit 1
echo "NODE ${NODE_NAME:-$(hostname)} cpus=$(nproc) t=$(date +%T)"
if ! west build -p always -b stm32f4_disco -d "$BUILD" "$WORK/trusted/smoke/latency" \
     > "$OUT/build.log" 2>&1; then
  echo BUILD_FAIL; grep -m20 -E 'error|Error' "$OUT/build.log"; exit 1
fi
echo "BUILD_OK warnings=$(grep -c 'warning:' "$OUT/build.log")"
ELF="$BUILD/zephyr/zephyr.elf"
fly() {
  local label="$1" mode="$2" limit="$3"
  local d="$OUT/$label"
  mkdir -p "$d"
  cat > "$d/run.resc" <<RESC
include @$WORK/trusted/smoke/latency/EdgeLog.cs
logLevel 3
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
sysbus Unregister sysbus.fsmcBank1
sysbus Unregister sysbus.rom1
sysbus Unregister sysbus.rom2
sysbus.nvic Frequency 168000000
sysbus.timer2 Frequency 84000000
machine LoadPlatformDescriptionFromString "edgelog: Miscellaneous.EdgeLog @ sysbus 0x50000000"
machine LoadPlatformDescriptionFromString "gpioPortD: { 0 -> edgelog@0; 3 -> edgelog@3 }"
sysbus LoadELF @$ELF
sysbus.uart4 CreateFileBackend @$d/console.log true
sysbus.edgelog LogPath "$d/edges.log"
sysbus.edgelog Mode $mode
emulation SetGlobalQuantum "00:00:00.000100"
emulation SetGlobalAdvanceImmediately true
emulation SetGlobalSerialExecution true
emulation RunFor "$limit"
quit
RESC
  rc=0
  /usr/bin/time -o "$d/time.txt" -f "wall=%e user=%U sys=%S maxrss_kb=%M" \
    timeout 1200 renode --disable-xwt --console --plain -e "include @$d/run.resc" \
    > "$d/renode.log" 2>&1 < /dev/null || rc=$?
  echo "ROW $label rc=$rc $(tail -1 "$d/time.txt") edges=$(wc -l < "$d/edges.log" 2>/dev/null || echo 0)"
  grep -E -m5 'error CS|Exception|\[ERROR\]' "$d/renode.log"
}
fly m0_100_a 0 00:00:25.000000
fly m0_100_b 0 00:00:25.000000
fly m1_500_a 1 00:00:08.000000
fly m2_1900_a 2 00:00:04.000000
fly m3_2ax_a 3 00:00:04.000000
fly m4_ramp1_a 4 00:00:03.000000
fly m4_ramp1_b 4 00:00:03.000000
fly m5_ramp10_a 5 00:00:03.000000
fly m6_print_a 6 00:00:03.000000
fly m7_compute_a 7 00:00:03.000000
fly m8_cost10_a 8 00:00:12.000000
fly m8_cost10_b 8 00:00:12.000000
fly m9_cost1900_a 9 00:00:12.000000
echo END_POD
