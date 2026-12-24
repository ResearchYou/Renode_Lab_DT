# Flash across resets (review probe, 2026-12-14)

One STM32F4 (`stm32f4_discovery-kit.repl`, Renode 1.16.1, Zephyr 4.4.1). `app/` counts its
boots in flash sector 11 (0x080E0000) with Zephyr's stock STM32 flash driver, erases the
sector on the 4th boot, writes 0xFFFFFFFF over a programmed word, and counts boots in a
`__noinit` RAM word. `run.sh` builds it and runs it under each reset method.

Run: `./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware <this dir>
--firmware-path /work/p --cpu 2 --mem 2Gi --cmd 'bash /work/p/run.sh'`.

Results (runs cz-flash-reset1..3, details in the LEDGER):

| Reset in the .resc | Reboots | Flash | RAM |
|---|---|---|---|
| `cpu Reset` | yes | kept | kept (warm reset) |
| `machine Reset` with `macro reset "sysbus LoadELF @<elf>; sysbus.nvic Frequency 168000000"` | yes | kept | cleared (power cut) |
| `machine Reset` without the macro | no: "PC does not lay in memory", CPU halted | | |
| `sysbus Reset` | no | | |

- "Cleared" in the second row is the work of `LoadELF`, which zero-fills the RAM segments of this
  ELF, `.noinit` included. `machine Reset` itself keeps the RAM: with another ELF in the macro the
  word survives (sp08-chain-reset, 2026-12-24). For a power cut use `Resc.power_cut` of labkit.
- Flash outside the ELF starts as 0x00, not 0xFF; erase fills 0xFF.
- Writes and erases are instant (4 bytes 13 us, 128 KB erase 9 us of virtual time).
- Program-only-1-to-0 is not enforced: 0xFFFFFFFF over a programmed word reads back
  0xFFFFFFFF, return code 0.
- Without `sysbus.nvic Frequency 168000000` in the macro, the NVIC is back at 72 MHz after the
  reset.
