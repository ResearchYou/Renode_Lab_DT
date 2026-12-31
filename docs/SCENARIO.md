# TideMark: write a driver from a datasheet

A harbour tide gauge reads the weather-side pressure with an STM32F4 Discovery board (Zephyr
4.4.1, Renode 1.16.1) and an invented sensor, the TM24, on SPI with chip select and interrupt.
The student gets the [datasheet](../ide/problem/DATASHEET.md) and writes `src/tm24.c`; the
chip is a trusted C# model that logs every frame.

**Levels.** Level 1: polled single-shot driver, a line every 100 ms.  Level 2: continuous mode,
the FIFO and its watermark interrupt, brown-out and slow start; its starter is the level 1
solution.  The statements are [level 1](../ide/problem/problem.md) and
[level 2](../levels/2/problem/problem.md).

## Checks

Points are the SPEC's weight column plus one for `trusted-inputs` (18 at level 1, 23 at level 2).
The evidence column is the SPEC's section 5 table with its corrections of 27 December (weights 17
and 22, line count 75 %).

| Check | L | Group | W | Requirements | Evidence file and line kind | Participant can write? |
|---|---|---|---:|---|---|---|
| `build` | 1/2 | build | 1 | builds | compiler output | no (harness build) |
| `host-tests` | 1/2 | build | 1 | R3, R6, R10 pure functions | host suite raw values (`labkit.hostjudge`) | yes, weight 1 only |
| `trusted-inputs` | 1/2 | security | 1 | the grader's files unchanged | content and rights of the harness files before and after the participant's code | no |
| `reset-timing` | 1/2 | functional | 1 | R1 | `tm24.log`: reset frame, next `CS_EDGE 0` gap >= 2800 us, no `IGNORED_FRAME` at boot | no (model) |
| `identity` | 1/2 | functional | 1 | R2 | `tm24.log`: 0x00 read with `rx=0x24` before PROM or control writes | no (model) |
| `prom-crc` | 1/2 | security | 2 | R3, R12 | run A: PROM in one 25-byte frame, then data; run B: one `FAULT PROM`, no `T=`, no write after the PROM read | UART text and model log against the drawn plans |
| `busy-read` | 1 | robustness | 2 | R4 | `tm24.log`: `BUSY_START`, `BUSY_DONE`, no `BUSY_READ`; raw read >= 4100 us after the trigger; 100 +- 5 ms | no (model) |
| `raw-one-frame` | 1 | functional | 2 | R5 | `tm24.log`: one 7-byte 0x90 frame per sample, one `LATCH` | no (model) |
| `line-period` | 1 | functional | 2 | R6 period | `uart.log`: `T=` lines 100 +- 5 ms apart, >= 75 % of the expected lines | line timestamp hook; text |
| `line-values` | 1 | functional | 3 | R6 T/P/C | `uart.log` against `LATCH`: P, C exact, T within 1.5 ms, one line per latch | UART text compared with model |
| `protocol` | 1/2 | robustness | 1 | R7 | `tm24.log`: no `RESERVED_WRITE`, `FRAME_OVER`, `BAD_CMD`; frames <= 97 bytes | no (model) |
| `fifo-config` | 2 | functional | 1 | R8 | `tm24.log`: `WRITE` 0x03 = 0x02, 0x02 = 0x12; `CONT_START`; `IRQ 1` at level 4 | no (model) |
| `fifo-drain` | 2 | functional | 2 | R9 | `tm24.log`: each `FIFO_READ_FRAME` whole, after `IRQ 1`, <= 5000 us | no (model) |
| `fifo-overrun` | 2 | robustness | 2 | R8 no overrun | `tm24.log`: at least 750 `FIFO_PUSH` lines, no `FIFO_OVERRUN`, no STATUS bit 3, level never near 16 | no (model) |
| `fifo-samples` | 2 | functional | 4 | R10 | `uart.log` against `FIFO_POP`: every sample once, in order, P, C exact, T within 1.5 ms | UART text compared with model |
| `por-recovery` | 2 | safety | 3 | R11 | `tm24.log` `BROWNOUT`; one `FAULT POR` within 50 ms; next `FIFO_PUSH` within 100 ms; `STATUS_CLEAR por=1` | UART text compared with model |
| `boot-retry` | 2 | robustness | 2 | R13 | `tm24.log`: frames in the 0xFF window, `rx=0x24` after; first data line within 100 ms of its end | UART text and model |
| `run-completes` | 1/2 | build | 1 | run ends by itself | both runs: Renode rc 0, end marker, model's last line | no (harness) |

## What is trusted

The chip model, the line hook, the plans, the checks and the host suite are root-only in the
image; the participant's code runs as another user and is dead before the seed is drawn.  Only
`src/tm24.c` is taken from the participant.  See [TRUSTED.md](TRUSTED.md) and, for margins,
void rules and wrong drivers, [INSTRUCTOR.md](INSTRUCTOR.md).
