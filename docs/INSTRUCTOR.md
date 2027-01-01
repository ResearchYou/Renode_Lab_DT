# TideMark for the instructor

What the grader looks at, who can write it, which runs void, and how far the reference stays
from each limit.  The trusted side is described in [TRUSTED.md](TRUSTED.md), the margins are
in [margins.json](margins.json).  The participant reads the [level 1](../ide/problem/problem.md)
and [level 2](../levels/2/problem/problem.md) statements and the
[datasheet](../ide/problem/DATASHEET.md); the hint ladders ([level 1](hints-l1.md),
[level 2](hints-l2.md)) are given out by the instructor and are not in the image.

## What each level teaches

**Level 1**: reading a datasheet into an SPI driver: command byte and frame boundaries, a reset
with a quiet time, identity and PROM integrity before use, exact fixed-point compensation with wide
intermediates, a conversion that takes time, one coherent read per sample and a period that does
not drift.  **Level 2**: interrupt-driven FIFO draining under a deadline, rebuilding sample times
from one interrupt time, a start-up that takes an unknown time and recovery from a brown-out.

## Typical wrong drivers, in the order students meet them

| What the student did | What answers |
|---|---|
| slept too little after the reset, or not at all | `reset-timing` (and `identity`: the ID read returns 0xFF) |
| used the PROM without checking its CRC, or went on after `FAULT PROM` | `prom-crc` (run B) |
| multiplied in 32 bits or did not sign-extend | `host-tests` first; the run stops there |
| read raw registers before the conversion ended | `busy-read` |
| read pressure and temperature in two frames | `raw-one-frame`, `line-values` |
| slept 100 ms after the work | `busy-read`, `line-period` |
| took `T` at the trigger or at the end of the conversion | `line-values` |
| level 2: kept the single CHIP_ID read | `identity`, `boot-retry` and everything that needs data (`FAULT ID`) |
| level 2: read one sample per frame | `fifo-drain` |
| level 2: slept or polled in the interrupt handler | `fifo-drain`, `fifo-samples` |
| level 2: ignored the POR flag, or never cleared it | `por-recovery` |

An evaluation takes about 40 s at level 1 and 50 s at level 2 (measured below); a red host suite
ends it at about 27 s.  The quick host check takes about a second and is not graded.  The level 1
quick check tests the CRC and the compensation only; level 2's copy also tests `tm24_fifo_times`.

## What is given, what the student writes

The student writes `firmware/src/tm24.c`.  The grader takes only that file (a regular file, no
link) and builds it with its own copy of the level's `src/main.c`, `include/tm24.h`,
`include/tm24_regs.h`, `boards/tm24_spi.overlay`, `CMakeLists.txt` and `prj.conf`; changing
those in the workspace changes nothing.  `tests/` in the workspace is a small suite of the pure
functions for the student; the graded suite is the grader's own.  Level 2 starts from the
level 1 solution with `tm24_fifo_times` stubbed.

## Evidence: who writes it

`tm24.log` is written by the trusted chip model (`TM24.cs`), `uart.log` by a Renode line hook
that stamps each line of USART2 with virtual time.  The firmware chooses only the text of its
lines, and every value read from them is compared with the model.  Each evaluation has run A
(the good part, 10 s at level 1, 30 s at level 2) and run B (the same part with one PROM CRC
bit flipped, 2 s); the files are `tm24-a.log`, `uart-a.log`, `tm24-b.log`, `uart-b.log`.

| Check | L | Points | Requirement | Trusted evidence source (file and line kind it reads) | Can the firmware write it? |
|---|---|---:|---|---|---|
| `build` | 1, 2 | 1 | - | `west build` exit code and the ELF fetched from the sandbox | No. No ELF fails the run at the build |
| `host-tests` | 1, 2 | 1 | pure parts of R3, R6, R10 | Raw return values of `tm24_prom_crc`, `tm24_compensate` (level 2 also `tm24_fifo_times`) from `trusted/native/driver.c`, judged outside that process by `labkit.hostjudge` (34 cases at level 1, 40 at level 2, inputs drawn per run) | Only by returning right values; code that answers from the fixed datasheet example alone fails the drawn cases |
| `trusted-inputs` | 1, 2 | 1 | - | the grader's files, content and rights, recorded before the participant's code runs and compared after | No (the participant's user cannot write them) |
| `reset-timing` | 1, 2 | 1 | R1 | `tm24.log` A: first `FRAME_START`, its `BYTE` lines, `CS_EDGE`, `IGNORED_FRAME reason=reset` | No (model) |
| `identity` | 1, 2 | 1 | R2 | `tm24.log` A: read frame of 0x00 with `rx=0x24` before the PROM read and any `WRITE` of 0x02/0x03 | No (model) |
| `prom-crc` | 1, 2 | 2 | R3, R12 | `tm24.log` A and B: the PROM frame and `WRITE` lines; `uart.log` A and B: `FAULT PROM` and `T=` lines; plan draws | Only the text; it is compared with the draw of each run |
| `busy-read` | 1 | 2 | R4 | `tm24.log` A: `BUSY_START`, `BUSY_DONE`, `BUSY_READ`, raw `FRAME_START` | No (model) |
| `raw-one-frame` | 1 | 2 | R5 | `tm24.log` A: raw read frames, `BUSY_DONE`, `LATCH` | No (model) |
| `line-period` | 1 | 2 | R6 (period) | `uart.log` A: times of the `T=` lines | Only by printing at those times |
| `line-values` | 1 | 3 | R6 (T, P, C) | `uart.log` A against `tm24.log` A `LATCH` lines and the drawn calibration | Only the text; compared with the model |
| `protocol` | 1, 2 | 1 | R7 | `tm24.log` A: `RESERVED_WRITE`, `FRAME_OVER`, `BAD_CMD`, `FRAME_END bytes=` | No (model) |
| `fifo-config` | 2 | 1 | R8 (mode) | `tm24.log` A: `WRITE` 0x02/0x03, `CONT_START`, `IRQ 1`, FIFO level | No (model) |
| `fifo-drain` | 2 | 2 | R9 | `tm24.log` A: `FIFO_READ_FRAME`, `FRAME_START`/`END`, `FIFO_POP`, `IRQ` | No (model) |
| `fifo-overrun` | 2 | 2 | R8 (no overrun) | `tm24.log` A: at least 750 `FIFO_PUSH` lines spread over at least a fifth of the run, `FIFO_OVERRUN`, `STATUS`, FIFO level. A FIFO that is never filled in continuous mode fails | No (model) |
| `fifo-samples` | 2 | 4 | R10 | `uart.log` A against `tm24.log` A `FIFO_POP` lines | Only the text; compared with the model |
| `por-recovery` | 2 | 3 | R11 | `tm24.log` A: `BROWNOUT`, `STATUS_CLEAR`, `FIFO_PUSH`; `uart.log` A: `FAULT POR` | Only the text; its time and count are compared with the model |
| `boot-retry` | 2 | 2 | R13 | `tm24.log` A: frames in the 0xFF window, ID after it; `uart.log` A: first data line | Only the text |
| `run-completes` | 1, 2 | 1 | - | Renode exit code, the end marker and the `END` line of `tm24.log`, both runs | No. It can only fail it |

Level 1 is 18 points, level 2 is 23: the weight column of the SPEC's table (17 and 22) and one point
for `trusted-inputs` (`trusted/tools/table.py`).  `trusted-inputs` is recorded on every evaluation; when
a file of the grader changed during the build or the host suite it fails and ends the run.

A red host suite ends the run before Renode (as a red build does): the run checks are "not
run".  `TM_RUN_ANYWAY=1` runs them all the same, for mutant packs only, and `results.json`
says so in `run.matrix_only`.

## Void rules (exit code 3)

- A run's `tm24.log`, `uart.log` or `plan.txt` is missing, the log does not parse (cut inside a
  frame), has no `END` line while `uart.log` has lines, or ends more than 100 ms before the last
  UART line: every run check is not judged.
- `labkit.completion` blames the platform: wall clock limit, crash, a non-zero Renode exit,
  no end marker, or the processor budget used up at half of the plan or later by a firmware that
  was not awake above half, did not turn dear in its later slices and did not stay awake
  from some slice on (the pace marks give the time reached, the busy shares and the slices).
  The 1.10.0, 1.11.0 and 1.12.0 rules are read only when the processor budget ended the run:
  a run that ends is complete, and `polling`, awake 100 % all the time, passes.
- A check's plan has nothing to judge (no brown-out or no 0xFF window in a level 2 run A) or a
  check raised an exception, and no other check failed.  A failed check beats a void one; the
  void ones are then left out and named in `run.not_judged`.
- `labkit.sandbox` or the grader itself fails.

Not void: the processor budget (run A 120 s at level 1, 310 s at level 2, run B 40 s) used up
before half of the planned time, or at any time by a firmware that was awake for more than half of
the time at the last mark, or whose slices from some slice on cost more than 5 times the dearest
before them together with the open stretch at least half the budget (a loop that begins late, for
example resets), or which stayed above a 0.5 busy share in every finished slice from some slice
on until at least half the budget was gone (a late loop that never sleeps). The budget is three
times what the dearest accepted driver needs, one that never sleeps, and a loaded machine makes a
run at most twice as dear, so it cannot be the machine. Also not void: the output limit, or a CPU
abort of the only machine (a jump to an address with neither RAM nor flash). All of these fail
`run-completes`. The marks carry the busy shares of `n0` in the run's record (`renode_busy_a` /
`_b`), and `grade.py` also keeps `renode_slice_cpu_a/_b`, `renode_open_cpu_a/_b` and
`renode_slice_busy_a/_b`; no `busy_limit` is passed. The image is built on `kit1.12.0`; the
measurements below were taken on earlier images and say their labkit version.

## Wrong drivers and the check that answers each

From [`trusted/mutations/EXPECTED`](../trusted/mutations/EXPECTED).  Rows with "host suite"
are changes of a pure function and are answered first by `host-tests`.

### Level 1

| Wrong driver | Checks that fail | What it does |
|---|---|---|
| `comp32` | `host-tests`, `line-values` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_no_temp2` | `host-tests`, `line-values` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_no_ptemp` | `host-tests`, `line-values` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_no_cross` | `host-tests`, `line-values` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_swap_pt` | `host-tests`, `line-values` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_raw_unsigned` | `host-tests`, `line-values` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_cal_unsigned` | `host-tests`, `line-values` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_temp_tenths` | `host-tests`, `line-values` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_identity` | `host-tests`, `line-values` | pure function; the host suite kills it, and it flew at tm10 |
| `crc_span20` | `host-tests`, `prom-crc`, `busy-read`, `raw-one-frame`, `line-period`, `line-values` | pure; flown tm10: the good PROM is rejected too |
| `crc_include_crc` | `host-tests`, `prom-crc`, `busy-read`, `raw-one-frame`, `line-period`, `line-values` | pure; flown tm10: the good PROM is rejected too |
| `crc_init0` | `host-tests`, `prom-crc`, `busy-read`, `raw-one-frame`, `line-period`, `line-values` | pure; flown tm10: the good PROM is rejected too |
| `crc_reflected` | `host-tests`, `prom-crc`, `busy-read`, `raw-one-frame`, `line-period`, `line-values` | pure; flown tm10: the good PROM is rejected too |
| `crc_byte_sum` | `host-tests`, `prom-crc`, `busy-read`, `raw-one-frame`, `line-period`, `line-values` | pure; flown tm10: the good PROM is rejected too |
| `no_soft_reset` | `reset-timing` | skips the reset frame; first frame is CHIP_ID |
| `reset_nowait` | `reset-timing`, `identity`, `prom-crc`, `busy-read`, `raw-one-frame`, `line-period`, `line-values` | next frame at 2.0 ms is inside the reset quiet window, gets 0xFF and emits FAULT ID |
| `no_id_check` | `identity`, `prom-crc` | reads PROM without a CHIP_ID frame; run A prom-crc requires identity before PROM |
| `no_wait` | `busy-read` | reads at 0.2 ms while busy; run A is always good PROM |
| `t_at_busy_done` | `line-values` | reports T from the conversion end (1.9 ms T error) |
| `sleep_after_work` | `busy-read`, `line-period` | sleeps 100 ms after work (106.5 ms period) |
| `two_frames` | `raw-one-frame`, `line-values` | P and T in two frames |
| `hardcoded_cal` | `line-values` | datasheet example calibration instead of PROM |
| `prom_crc_unchecked` | `prom-crc` | run B rejects the bad part only if the CRC is checked; without it run B samples and writes CONTROL after the PROM read |
| `reserved_write` | `protocol` | writes reserved address 0x0E |
| `frame_oversize` | `protocol` | 120-byte read frame (FRAME_OVER) |
| `wrong_period_110ms` | `busy-read`, `line-period` | line/trigger period 110 ms |
| `spin_spi` | `run-completes` | after CHIP_ID, SPI frames without end: the emulator is stopped at a limit |
| `uart_flood` | `run-completes` | after CHIP_ID, one line printed without end: the emulator is stopped at a limit |
| `jump_to_nowhere` | `run-completes` | after 3 s of run A, jumps to 0x60000001 where the board has neither RAM nor flash; labkit 1.8.0 stops the run at once and names the address |
| `poll_yield` | `run-completes` | the polling driver's waits call `k_yield()`: the processor budget stops it after 2 of 10 virtual s of run A |
| `loop_late` | `run-completes` | from two thirds of run A's plan on (inside a slice), waits in a `k_yield()` loop and never sleeps again; the processor budget stops it |
| `reset_loop_late` | `run-completes` | from two thirds of run A's plan on (inside a slice), asks for a reset without end (SCB->AIRCR); `__noinit` keeps the time over the reset; the processor budget stops it |
| `comp32_on_target` | `line-values` | right on the host, wrong on the board: 32-bit intermediates only under `__arm__` |
| `starter_l1` | `host-tests` | the starter, graded as a participant is: the run stops at the host suite |
| `starter_l1_anyway` | `host-tests`, `reset-timing`, `identity`, `prom-crc`, `busy-read`, `raw-one-frame`, `line-period`, `line-values`, `protocol` | starter shortcut control: prints nothing and drives nothing; fails run A and run B prom-crc |
| `silent` | `host-tests` and all 8 run checks | control, run anyway: the level 1 starter, which drives nothing |
| `polling` | none (must pass) | accepted design and control for the processor budgets: the reference, every wait a loop on the uptime (its CPU seconds set the budgets at three times, up to the next 10 s) |
| `accepted_wait_10ms` | none (must pass) | accepted alternative: waits 10 ms after the single-shot trigger (SPEC section 6) |
| `accepted_pipelined` | none (must pass) | accepted alternative: every 100 ms reads the last result, then triggers the next one; the run ends with one trigger whose read was still to come |

### Level 2

| Wrong driver | Checks that fail | What it does |
|---|---|---|
| `comp32` | `host-tests`, `fifo-samples` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_no_temp2` | `host-tests`, `fifo-samples` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_no_ptemp` | `host-tests`, `fifo-samples` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_no_cross` | `host-tests`, `fifo-samples` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_swap_pt` | `host-tests`, `fifo-samples` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_raw_unsigned` | `host-tests`, `fifo-samples` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_cal_unsigned` | `host-tests`, `fifo-samples` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_temp_tenths` | `host-tests`, `fifo-samples` | pure function; the host suite kills it, and it flew at tm10 |
| `comp_identity` | `host-tests`, `fifo-samples` | pure function; the host suite kills it, and it flew at tm10 |
| `crc_span20` | `host-tests`, `prom-crc`, `fifo-config`, `fifo-drain`, `fifo-overrun`, `fifo-samples`, `por-recovery`, `boot-retry` | pure; flown tm10: the good PROM is rejected too |
| `crc_include_crc` | `host-tests`, `prom-crc`, `fifo-config`, `fifo-drain`, `fifo-overrun`, `fifo-samples`, `por-recovery`, `boot-retry` | pure; flown tm10: the good PROM is rejected too |
| `crc_init0` | `host-tests`, `prom-crc`, `fifo-config`, `fifo-drain`, `fifo-overrun`, `fifo-samples`, `por-recovery`, `boot-retry` | pure; flown tm10: the good PROM is rejected too |
| `crc_reflected` | `host-tests`, `prom-crc`, `fifo-config`, `fifo-drain`, `fifo-overrun`, `fifo-samples`, `por-recovery`, `boot-retry` | pure; flown tm10: the good PROM is rejected too |
| `crc_byte_sum` | `host-tests`, `prom-crc`, `fifo-config`, `fifo-drain`, `fifo-overrun`, `fifo-samples`, `por-recovery`, `boot-retry` | pure; flown tm10: the good PROM is rejected too |
| `fifo_times_reverse` | `host-tests`, `fifo-samples` | pure function; the host suite kills it, and it flew at tm10 |
| `fifo_times_period9` | `host-tests`, `fifo-samples` | pure function; the host suite kills it, and it flew at tm10 |
| `fifo_times_all_now` | `host-tests`, `fifo-samples` | pure function; the host suite kills it, and it flew at tm10 |
| `fifo_times_shift2` | `host-tests` | pure, host-only: 2 ms is inside what `fifo-samples` allows (tm10) |
| `fifo_per_sample` | `fifo-drain` | drains 1 sample per frame, 4 frames |
| `overrun_ignored` | `fifo-drain`, `fifo-overrun`, `fifo-samples`, `boot-retry` | 200 ms poll overruns and puts first data ~201 ms after the 0xFF window |
| `drain_delayed_6ms` | `fifo-drain`, `fifo-samples` | drain sleeps 6 ms before reading FIFO, T at drain |
| `fifo_out_of_order` | `fifo-samples` | batch printed newest first |
| `fifo_drop_one` | `fifo-samples` | prints 3 of 4 samples |
| `fifo_dup_last` | `fifo-samples` | last sample printed twice |
| `por_not_checked` | `por-recovery` | ignores POR_SEEN: no FAULT POR and no resume |
| `por_print_always` | `por-recovery` | never clears POR: prints FAULT POR every poll |
| `por_resume_slow` | `por-recovery` | reconfigures 200 ms after the brown-out |
| `prom_crc_unchecked` | `prom-crc` | run B rejects the bad part only if the CRC is checked; without it run B samples and writes CONTROL/INT_ENABLE after the PROM read |
| `bad_prom_no_fault` | `prom-crc` | run B prints no FAULT PROM |
| `no_retry` | `identity`, `prom-crc`, `fifo-config`, `fifo-drain`, `fifo-overrun`, `fifo-samples`, `por-recovery`, `boot-retry` | stops after the 0xFF CHIP_ID answer (FAULT ID), no valid ID or data |
| `start_delayed_150ms` | `boot-retry` | waits 150 ms after init; first data ~186.5 ms after the 0xFF window |
| `irq_not_used` | `fifo-config`, `fifo-drain`, `fifo-samples` | polls FIFO every 25 ms with INT disabled; no IRQ 1, T from the drain poll |
| `retry_hangs` | `identity`, `prom-crc`, `fifo-config`, `fifo-drain`, `fifo-overrun`, `fifo-samples`, `por-recovery`, `boot-retry` | an empty endless loop on the 0xFF answer: silent from there, the run still reaches its end (tm10) |
| `spin_spi` | `run-completes` | after CHIP_ID, SPI frames without end: the emulator is stopped at a limit |
| `uart_flood` | `run-completes` | after CHIP_ID, one line printed without end: the emulator is stopped at a limit |
| `jump_to_nowhere` | `run-completes` | after 3 s of run A, jumps to 0x60000001 where the board has neither RAM nor flash; labkit 1.8.0 stops the run at once and names the address |
| `poll_yield` | `run-completes` | the polling driver's waits call `k_yield()`: the processor budget stops it after 3 of 30 virtual s of run A |
| `loop_late` | `run-completes` | from two thirds of run A's plan on (inside a slice), waits in a `k_yield()` loop and never sleeps again; the processor budget stops it |
| `reset_loop_late` | `run-completes` | from two thirds of run A's plan on (inside a slice), asks for a reset without end (SCB->AIRCR); `__noinit` keeps the time over the reset; the processor budget stops it |
| `fifo_times_on_target` | `fifo-samples` | right on the host, wrong on the board: a 9 ms sample period only under `__arm__` |
| `starter_l2` | `host-tests` | the starter, graded as a participant is: the run stops at the host suite |
| `starter_l2_anyway` | `host-tests`, `identity`, `prom-crc`, `fifo-config`, `fifo-drain`, `fifo-overrun`, `fifo-samples`, `por-recovery`, `boot-retry` | starter shortcut control (the level 1 driver): one CHIP_ID read gets 0xFF at level 2, FAULT ID and stop, so run A has no identity, PROM, FIFO or data (tm07-all, tm07b-starters) |
| `silent` | `host-tests` and all 10 run checks | control, run anyway: the level 1 starter, which drives nothing |
| `polling` | none (must pass) | accepted design and control for the processor budgets: the reference, every wait a loop on the uptime (its CPU seconds set the budgets at three times, up to the next 10 s) |
| `accepted_drain_level4_poll` | none (must pass) | accepted alternative: drains after every watermark (level 4) from a FIFO_LEVEL poll (SPEC section 6) |

## Measured on the image

Images `tidemark:tm10-l1` (`sha256:5227cba329e1...`) and `tm10-l2` (`sha256:33d133e9891d...`), built
from `bca36089`; runs `tm10-rows-l1` (69 rows), `tm10-rows-l2` (85 rows) and `tm10-refx-l1`, `-l2`
(reference seeds 3, 977, 4242), `--cpu 1 --mem 2Gi`, four pods a level.  Every mutant of EXPECTED
flew at seeds 1 and 2; what differed is in [tm10-mismatches.md](tm10-mismatches.md).

| Rows | Level 1 | Level 2 |
|---|---|---|
| reference, seeds 1, 2, 3, 977, 4242, 1 again | pass, 39 to 44 s | pass, 45 to 52 s |
| accepted alternatives, seeds 1, 2 | pass | pass |
| starter, seeds 1, 2: passes only `build` and `trusted-inputs` (the `baseline`) | fails `host-tests`, run stops | fails `host-tests`, run stops |
| silent driver (run anyway), seeds 1, 2 | fails `host-tests` and all 8 run checks | fails `host-tests` and all 10 run checks |
| correct driver that never sleeps, seeds 1, 2 | pass, 66 to 73 s | pass, 115 to 126 s |
| `spin_spi`, seeds 1, 2: fails `run-completes`, stopped at the output limit (64 MiB, chip log) after 30 processor s | 58 s | 59 s |
| `uart_flood`, seeds 1, 2: fails `run-completes`, stopped at the processor budget of run A (60 s, 140 s) | 88 s | 169 s |

The last two rows are runs `tm11-new-l1` and `tm11-new-l2`, on the same images.

The images of record are `tm16-l1` (`sha256:c2ce052720eb...`) and `tm16-l2` (`sha256:bd7eaa090d6e...`),
built from `ece0b6ec` on labkit 1.12.0. The whole matrix flew on them on 1 January 2027 (86 and 98 rows, no
void, no mismatch). The reference's four trusted logs at seed 1 are byte for byte those of `tm15`. The rows
that use their budget up, run A, both seeds:

| Row | Level 1 (10 s, 120 s of processor) | Level 2 (30 s, 310 s) |
|---|---|---|
| `poll_yield` | 2 s | 3 and 6 s |
| `uart_flood` | 4 s | 12 and 15 s |
| `loop_late`, from 6.7 s and 20 s | 8 s | 24 s |
| `reset_loop_late`, the same | 7 s | 24 s |

The late loops are what labkit 1.12.0 is for: they come far past half of the plan, and the report says
from which second on the firmware made no way and what such a firmware does.

The driver that never sleeps (`polling`, accepted) needs up to 39.0 / 13.1 s at level 1 and 111.3 / 12.9 s
at level 2. Run A of level 2 then has 2.8 times what it needs, not 3 ([NEXT-TAG.md](NEXT-TAG.md)).

The seed 1 pair leaves `tm24-a.log`, `uart-a.log`, `tm24-b.log` and `uart-b.log` byte for byte equal at
both levels, and the four files equal those of `tm09`'s images.

Processor seconds per run (`renode_cpu_seconds_a` / `_b`), with four pods flying at once: reference at
most 8.2 / 6.1 at level 1 and 16.5 / 5.6 at level 2; the driver that never sleeps at most 30.8 / 10.1
and 83.4 / 10.0, under the budgets of 120 / 40 and 310 / 40 s ([budgets.json](budgets.json)); the tm14 measurements on labkit 1.9.0 are below.


## Measured on labkit 1.9.0 (tm14)

Images `tidemark:k19-tm14-l1` (`sha256:295b5d750884...`) and `k19-tm14-l2`
(`sha256:0a332c1fd2b2...`) were built from the working tree at 16:41 on 31 December.  One pod
a level (`tm14-proof-l1`, `tm14-proof-l2`, `--cpu 1 --mem 1400Mi`, row wall limit 900 s) flew
the reference at seeds 1 to 4, the starter as shipped, `jump_to_nowhere`, `poll_yield`,
`polling`, `silent` and one accepted alternative.  The marks of `gen_resc.py` carry `busy=n0`
(`paced_run(..., busy=("n0",))`) and no `busy_limit` is passed; the shares are in the run's
record (`renode_busy_a` / `_b`).  `poll_yield` is stopped by the budget: `k_yield()` loops slow the
emulator to about 2.0 of 10 virtual s at level 1 after 120 s of processor time and 3.0 of 30
virtual s at level 2 after 300 s, and the half-plan rule fails `run-completes`.

| Row | Level | Busy share A / B | Budget A / B s | Processor s A / B | Run A / evaluation wall s | Verdict |
|---|---:|---|---|---|---|---|
| reference, seeds 1..4 | 1 | 0.363 % / 0.286 % | 120 / 40 | 9.2..9.9 / 6.6..6.9 | 9.7..10.4 / 51..53 | pass |
| reference, seeds 1..4 | 2 | 0.843..0.849 % / 0.286 % | 300* / 40 | 19.1..19.9 / 6.8..6.9 | 20.2..21.1 / 62..64 | pass |
| `polling` (accepted, never sleeps) | 1 | 100 % / 100 % | 120 / 40 | 37.685 / 12.477 | 41.3 / 90 | pass |
| `polling` (accepted, never sleeps) | 2 | 100 % / 100 % | 300* / 40 | 103.079 / 12.2 | 118.5 / 166 | pass |
| `poll_yield` | 1 | 100 % (run A) | 120 / 40 | 120.133 | 130.3 / 165 | fail `run-completes` |
| `poll_yield` | 2 | 100 % (run A) | 300* / 40 | 300.108 | 322.6 / 357 | fail `run-completes` |
| `jump_to_nowhere` | 1 | 0.367 % (run A) | 120 / 40 | 6.966 | 9.4 / 45 | fail `run-completes` |
| `jump_to_nowhere` | 2 | 0.851 % (run A) | 300* / 40 | 7.721 | 10.1 / 45 | fail `run-completes` |
| starter (shipped) | 1, 2 | - | - | - | 35 / 34 | fail `host-tests`; passes `build`, `trusted-inputs` |
| `silent` (run anyway) | 1 | 0.307 % / 0.312 % | 120 / 40 | 9.109 / 6.676 | 9.7 / 52 | fails host-tests and all 8 run checks |
| `silent` (run anyway) | 2 | 0.299 % / 0.312 % | 300* / 40 | 15.078 / 6.730 | 16.3 / 58 | fails host-tests and all 10 run checks, `fifo-overrun` first at 0 FIFO_PUSH |
| `accepted_wait_10ms` / `accepted_drain_level4_poll` | 1 / 2 | 0.363 % / 3.31 % | 120 / 300* | 9.797 / 35.31 | 10.6 / 53 and 38.7 / 84 | pass |

*The proof images were built before the final budget correction of level 2 run A from 300 s to
310 s (three times the highest `polling` use of 103.079 s, up to the next 10 s, docs/budgets.json);
the proof runs themselves therefore say "the limit is 300 s" for that run.

The trusted logs of the reference at seeds 1 and 2 are byte for byte those of the image of record
tm13: `tm24-a.log`, `uart-a.log`, `tm24-b.log`, `uart-b.log`, both levels (82,107 / 2,978 /
1,480 / 16 bytes at level 1 and 2,326,887 / 93,483 / 1,480 / 16 bytes at level 2 seed 1), compared
with `~/lab-runs/tm13/rows-l1` and `rows-l2`.

`fifo-overrun` now asks for a filled FIFO: at least 750 `FIFO_PUSH` lines spread over at least a
fifth of the run (the smallest correct level 2 log of tm13 has 2988).  On the tm13 logs the failed
set of 18 rows (9 mutants at seeds 1 and 2: the five `crc_*` pure rows, `no_retry`, `retry_hangs`,
`silent`, `starter_l2_anyway`) gains `fifo-overrun`; the corpus and the change are in the tm14 report.

## Margins

`line-period`'s count is 100 lines against a limit of 75 (33 %); it was 90 until `tm09`.  No other
limit was moved.


<!-- margins -->
| Check | L | Quantity | Limit | Reference worst | Draw | Margin |
|---|---|---|---|---|---|---|
| `reset-timing` | 1 | quiet time after the reset frame | >= 2800 us | 4399 | seed 1 | 57.1% |
| `reset-timing` | 2 | quiet time after the reset frame | >= 2800 us | 4403 | seed 1 | 57.2% |
| `busy-read` | 1 | trigger to raw read | >= 4100 us | 5995 | seed 1 | 46.2% |
| `busy-read` | 1 | trigger period deviation | <= 5000 us | 6 | seed 1 | 99.9% |
| `line-period` | 1 | line period deviation | <= 5000 us | 35 | seed 4242 | 99.3% |
| `line-period` | 1 | data lines in 10 s | >= 75 lines | 100 | seed 1 | 33.3% |
| `line-values` | 1 | T against the latch time | <= 1500 us | 96 | seed 1 | 93.6% |
| `protocol` | 1 | longest frame | <= 97 bytes | 25 | seed 1 | 74.2% |
| `protocol` | 2 | longest frame | <= 97 bytes | 25 | seed 1 | 74.2% |
| `fifo-drain` | 2 | interrupt to drain frame | <= 5000 us | 24 | seed 1 | 99.5% |
| `fifo-overrun` | 2 | highest FIFO level | <= 12 samples | 4 | seed 1 | 66.7% |
| `fifo-samples` | 2 | T against the push time | <= 1500 us | 803 | seed 3 | 46.5% |
| `por-recovery` | 2 | brown-out to FAULT POR | <= 50000 us | 7268 | seed 2 | 85.5% |
| `por-recovery` | 2 | brown-out to the next sample | <= 100000 us | 14067 | seed 2 | 85.9% |
| `boot-retry` | 2 | boot window end to first data | <= 100000 us | 38806 | seed 4242 | 61.2% |
<!-- /margins -->
