#!/usr/bin/env bash
# QuakeNet qn-01 Renode smoke: one station fed its RESD file for 5 virtual s with serial
# execution; the probe prints every sample it reads and tools/check_samples.py compares the
# printed samples with the generator's.
#
#   bash tools/smoke_sensor.sh SEED
#
# Everything runs inside the lab image (see trusted/README.md); the script builds the probe
# app once, generates the seed's files, runs Renode for 5 virtual s and prints the sample
# comparison (the last line is ``samples: PASS n=500/500`` or ``samples: FAIL ...``).
set -euo pipefail

SEED="${1:-1}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
W=/tmp/qn01-smoke
SECONDS_VIRT=5
START_MS=0
STATION=S1
NOMINAL_HZ=168000000
ROLE_WORD=0x080FC000
PLATFORM=/opt/renode/platforms/boards/stm32f4_discovery-kit.repl

rm -rf "$W"
mkdir -p "$W"
cp -r "$HERE" "$W/trusted"

echo "== generate seed $SEED"
python3 "$W/trusted/gen/quake_gen.py" --seed "$SEED" --out "$W/run"

echo "== build probe app"
( cd /opt/zephyrproject/zephyr
  west -q build -p always -b stm32f4_disco -d "$W/build" "$W/trusted/node" \
      -- -DDTC_OVERLAY_FILE="$W/trusted/node/app.overlay" > "$W/build.log" 2>&1 ) \
    || { echo "build failed"; tail -20 "$W/build.log"; exit 1; }

cat > "$W/smoke.resc" <<EOF
include @$W/trusted/renode/QnAccel.cs
emulation CreateUARTHub "radio"
emulation SetGlobalSerialExecution true
mach create "n1"
machine LoadPlatformDescription @$PLATFORM
sysbus.nvic Frequency $NOMINAL_HZ
machine LoadPlatformDescriptionFromString "acc: Miscellaneous.QnAccel @ sysbus 0x50001000 { IRQ -> nvic@62 }"
sysbus LoadELF @$W/build/zephyr/zephyr.elf
sysbus WriteDoubleWord $ROLE_WORD 7
sysbus.usart2 CreateFileBackend @$W/n1.log true
sysbus.acc Path @$W/run/$STATION.resd
sysbus.acc StartMs "$START_MS"
mach set "n1"
connector Connect sysbus.usart3 radio
emulation RunFor "$SECONDS_VIRT"
log "TAG0"
log "INS0="
sysbus.acc Ticks
sysbus.acc Count
sysbus.acc Underruns
log "ERR0"
log "TAG1"
log "INS1="
sysbus.acc ResdApplied
log "ERR1"
quit
EOF

echo "== renode (serial execution, $SECONDS_VIRT virtual s)"
set +e
timeout 600 renode --disable-xwt --console "$W/smoke.resc" > "$W/console.log" 2>&1
rc=$?
set -e
sed -i 's/\x1b\[[0-9;]*m//g' "$W/console.log"
echo "renode rc=$rc, console tail:"
tail -5 "$W/console.log" | cut -c1-200

python3 "$W/trusted/tools/check_samples.py" --resd "$W/run/$STATION.resd" --log "$W/n1.log" \
    --seconds "$SECONDS_VIRT"