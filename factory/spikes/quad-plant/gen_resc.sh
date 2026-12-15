#!/usr/bin/env bash
# Writes the .resc of one mode, seed and length. Usage: gen_resc.sh OUT_RESC MODE SEED SECONDS
# MODE is kept for the run matrix; the hub and the controller are the same in every run.
# The hub is appended with LoadPlatformDescriptionFromString (the YubiKey lab's way); its IRQ
# goes to NVIC line 62, the line csharp-irq-probe verified (cz-tickirq1). Q2 reads
# TIM3 through the hub's own system-bus access.
set -euo pipefail

OUT="$1"
MODE="$2"
SEED="$3"
SECONDS_VIRT="$4"
ELF="${ELF:?ELF must point at the firmware}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DURATION=$(printf '00:00:%02d.000000' "$SECONDS_VIRT")

cat > "$OUT" <<RESC
include @$HERE/QuadPlant.cs
mach create "quad"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
sysbus.nvic Frequency 168000000
machine LoadPlatformDescriptionFromString "hub: Miscellaneous.QuadPlant @ sysbus 0x50000000 { IRQ -> nvic@62 }"
sysbus.hub Seed $SEED
sysbus.hub Line 62
sysbus.hub LogPath @/tmp/run/plant.csv
sysbus.hub LatencyPath @/tmp/run/latency.txt
sysbus.hub RunSeconds $SECONDS_VIRT
sysbus LoadELF @$ELF
sysbus.hub Start 1
sysbus.usart2 CreateFileBackend @/tmp/out/uart.txt true
emulation RunFor "$DURATION"
sysbus.hub PhysHzProbe
sysbus.hub RunSeconds
quit
RESC