# TideMark: write a driver from a datasheet (design spec)

Branch `dev/tidemark-spec`; scenario branch (when built) `stm32f4/tidemark`. Status: spec. One
STM32F4 Renode machine, one trusted C# chip model (`TM24.cs`). The host model in this directory
(`tm24.py`) proves the numbers; every number below is from
`python tm24.py --runs 1000` unless marked "spike" (`drv01-q7b`, `drv01-q3c`, `drv01-q4`, `drv01-q5e`).

The design is fixed by the task brief D1 to D9. None had to be bent; the only judgement calls
inside them are the watermark level (4 samples: with 8 the first line after the boot 0xFF window
would leave only 20 % on R13's 100 ms limit) and the timed tolerances in section 3, all chosen so
the reference keeps at least 25 % on every limit.

## 1. Story, goals, what the student writes

A harbour tide gauge reads the weather-side pressure as a proxy for the tide: its board is a
STM32F4 Discovery running Zephyr 4.4.1 and an invented pressure and temperature sensor, the
TM24, on SPI1. The trusted side is the chip: a C# peripheral on the board's SPI bus, its
chip-select and interrupt pins, that knows the true pressure and temperature drawn from the
seed and writes every SPI byte, chip-select edge, FIFO push/pop, interrupt edge and fault to a
log with virtual time. The UART is captured by Renode with virtual time. The student gets the
TM24 datasheet and writes the driver; no register map or formula is given in the statement.

The bench tests invented silicon: the TM24 is not a real part. It is same family of ideas as
barometric sensors (PROM calibration, 24-bit raw values, integer compensation, oversampling,
FIFO) but its register map and formula are its own.

Learning goals:
1. read a datasheet and build a driver from it: SPI mode 0, command byte, auto-increment, frame
   boundaries, chip-select discipline, maximum frame length;
2. reset and initialisation sequence with a minimum quiet time, identity check and PROM
   integrity check;
3. fixed-point integer compensation with sign extension, second-order terms and 64-bit
   intermediates, exact to the datasheet formula;
4. schedule a conversion from a period, wait the conversion table's time, never read while
   busy, and read a latched pair in one frame;
5. (level 2) FIFO, watermark interrupt, one-frame drain inside a deadline, sample reconstruction
   from the interrupt time;
6. (level 2) fault handling: brown-out with POR flag, bad PROM CRC, boot 0xFF window.

What the student writes: `firmware/src/tm24.c` and its `include/tm24.h` (the pure value
functions), inside a given Zephyr application (`main.c`, board overlay, SPI1/GPIO/UART setup
are given and replaced by the harness before the build). Level 1 is a polled single-shot
driver; level 2 adds continuous mode, the FIFO, the interrupt handler, and fault handling.

Typed lines (estimate from the reference driver's size; build task 3 measures them):

| File | L1 | L2 adds | Content |
|---|---:|---:|---|
| `src/tm24.c` reset/ID/PROM | 95 | 0 | soft reset, 2.8 ms wait, ID read, 24-byte PROM frame, CRC check |
| `src/tm24.c` compensation | 30 | 0 | pure `tm24_compensate` and CRC |
| `src/tm24.c` level 1 loop | 45 | 0 | 100 ms schedule, single shot OS=8, wait 5.5 ms, 7-byte read, UART line |
| `src/tm24.c` level 2 FIFO/IRQ | 0 | 105 | continuous OS=16, FIFO level/drain frame, ISR timestamp, `tm24_fifo_times`, UART lines |
| `src/tm24.c` level 2 faults | 0 | 70 | 10 ms status poll, `FAULT POR`, reconfig, 0xFF boot retry |
| total | **170** | **175** | both under the 250 limit |

## 2. Topology and models

One Renode machine: STM32F4 Discovery, Zephyr 4.4.1, `stm32f4_disco`. No other machine and no
network.

```
              SPI1 (mode 0, 1 MHz)                 tm24.log (trusted C# model)
 STM32F4  ------------------------------->  TM24.cs  + chip-select GPIO PA4 -> IGPIOReceiver
 (participant firmware)  <-----------------            + INT GPIO/NVIC line 62
              USART2 debug / data line  -->  uart.log (Renode line hook, virtual us timestamp)
```

The C# model (`trusted/renode/TM24.cs`) is `ISPIPeripheral` plus `IGPIOReceiver`, as the
`drv-spike` probe proved these interfaces are called by the Renode 1.16.1 STM32F4 SPI and GPIO
models:

- `byte Transmit(byte data)`; `void FinishTransmission()`. Zephyr's STM32 SPI driver does not
  call `FinishTransmission` (spike `drv01-q5e`), so chip-select is a board GPIO wired to the model
  as `gpioPortA: { 4 -> tm24_cs@0 }`, the map form the spike needed (`drv01-q5d` failed with
  `cs -> gpioa@4`); every `OnGPIO` edge is a frame start/end.
- `INT` is a level IRQ on a free NVIC line (spike `drv01-q3c` line 62), raised on FIFO watermark
  and cleared by the FIFO read that takes the level below 4.
- `LimitTimer(machine.ClockSource, 1_000_000, ...)` one-shot for conversion and reset-quiet
  timing and periodic 10 ms for continuous mode: spike `drv01-q4` showed 8.2 ms busy end and
  10 ms FIFO pushes with byte-identical two-run logs; interrupt latency is one 100 us quantum
  plus 1 us (`drv01-q3c`, 101 us).
- The model logs in virtual microseconds: `CS_EDGE`, `FRAME_START`, `BYTE frame= n= tx= rx=`,
  `FRAME_END n= bytes=`, `FRAME_OVER`, `WRITE addr= value=`, `RESET`, `IGNORED_FRAME`,
  `BUSY_START`, `BUSY_DONE`, `BUSY_READ`, `LATCH frame= sample= p_raw= t_raw=`, `FIFO_PUSH`,
  `FIFO_POP`, `FIFO_OVERRUN`, `FIFO_READ_FRAME`, `IRQ 1/0`, `STATUS value=`,
  `STATUS_CLEAR`, `RESERVED_WRITE`, `CONT_START`, `BROWNOUT`, `UART`.
- `uart.log` is written by a trusted line hook on the machine's USART2 with the virtual time in
  microseconds of each complete line; the hook is harness-owned and outside participant paths.

The chip state machine in `tm24.py` is the same one (`Chip`): registers, signed 24-bit raw
output, PROM with CRC-16, single-shot converter, 100 Hz continuous converter, FIFO of 16 with
watermark 4 and overrun, level interrupt, 2.8 ms reset quiet window, 0xFF boot window and
brown-out. The host model records 0.23 s of wall time per full 30 virtual s level-2 reference run
(Python, not Renode); Renode cost from the spike is 39 s wall and 0.86 GiB for 30 virtual s of
3000 10 ms transactions (`drv01-q7b`).

SPI speed is not visible to any `ISPIPeripheral` (`drv01-q6` for I2C, same interface in SPI):
the datasheet says at most 1 MHz and the statement configures 1 MHz in the given overlay, but
no check can see the clock. Not graded (risk in section 9).

## 3. Interface and requirements

Board: SPI1, mode 0, 8-bit, CS on PA4 (GPIO output, active low), INT on PA0/EXTI0/NVIC line 62
(the overlay is fixed by the harness). UART USART2 at 115200 8N1.

Registers (full map, reset values, frame diagrams in `DATASHEET.md`): ID 0x00 = 0x24; STATUS
0x01; CONTROL 0x02; INT_ENABLE 0x03; FIFO_LEVEL 0x04; FIFO_DATA 0x05; RESET 0x0F (write 0x5A);
PRESSURE_RAW 0x10-0x12 and TEMPERATURE_RAW 0x13-0x15 (signed 24-bit, latched together by the
first raw byte read in a frame); PROM 0x20-0x37 (C1..C10 signed 16-bit, 0xFFFF, CRC-16/CCITT-
FALSE over bytes 0-21). Command byte: bit 7 read/write, bit 6 zero, bits 5:0 address;
auto-increment inside a frame; FIFO_DATA does not advance the address. Conversion times:
OS 1,2,4,8,16,32,64 -> 0.6, 1.2, 2.2, 4.1, 5.8, 7.0, 8.2 ms. Maximum frame 97 bytes.

UART line: `T=<ms> P=<Pa> C=<centi-degC>` (one line per sample; `T` is the sample's latch time,
nearest millisecond; `P` in Pa; `C` in 0.01 degC). Fault lines: exactly `FAULT PROM` and
`FAULT POR`.

Limits and where their numbers come from. "Ref worst" is from `tm24.py --runs 1000`; the bench
check applies the requirement as written.

| # | L | Requirement | Limit | Source of the number | Ref worst (margin) |
|---|---|---|---|---|---:|
| R1 | 1 | Soft reset written first; next frame at least 2.8 ms after the reset frame's CS rise; no frame accepted inside | >= 2.8 ms | chip reset quiet time, datasheet timing table | 3.700 ms (32.1 %) |
| R2 | 1 | CHIP_ID read after the reset and equals 0x24 before any PROM read or configuration | exact | identity check against a wrong or absent part | identity frame in log |
| R3 | 1 | PROM read in one frame (24 data bytes, address 0x20) and CRC-16/CCITT-FALSE over bytes 0-21 compared with bytes 22-23; on mismatch exactly one `FAULT PROM` and no data line | exact | 24-byte PROM, CRC catches a single bit in any byte | all 1000 seeds |
| R4 | 1 | Single-shot conversion triggered every 100 ms +- 5 ms at oversampling 8 (4.1 ms); raw frame starts >= 4.1 ms after the trigger; no raw read while STATUS.BUSY; read at most 2 ms after conversion end is what the reference does, any wait that fits the period is allowed | >= 4.1 ms; 100 +- 5 ms | conversion table (4.1 ms at OS=8) and 100 Hz line rate | 5.400 ms (31.7 %); period 300 us (94 %) |
| R5 | 1 | Both raw values read in one frame: 7-byte frame command 0x90 + 6 data bytes, P and T of one latched sample | one frame | section 5 of datasheet: latch released at CS rise | 1 frame per sample |
| R6 | 1 | UART line every 100 ms +- 5 ms, `T=<ms> P=<Pa> C=<centi-degC>`; T within 1.5 ms of the chip's latch time; P and C exactly `compensate(p_raw, t_raw, cal)` of the raw pair latched for that frame | +-5 ms; +-1.5 ms; exact | 100 ms sample period; tick/quantum rounding 0.9 ms leaves 40 % on 1.5 ms; formula exact | period 500 us (90 %); T 0.499 ms (66.7 %) |
| R7 | 1 | No write to a reserved register; no frame longer than 97 bytes; command bit 6 zero | exact | datasheet sections 2 and 4 | 0 violations |
| R8 | 2 | Continuous mode at 100 Hz, oversampling 16 (5.8 ms); FIFO 16, watermark 4, watermark interrupt enabled; no FIFO overrun in a run | 160 ms to overrun | 16 samples x 10 ms; drain every 4 samples | 0 overruns; 744 drains in 30 s |
| R9 | 2 | Each drain is one FIFO_DATA frame reading every sample present (6 x N data bytes, 24 bytes at watermark); FIFO_DATA frame starts within the deadline of the watermark interrupt | <= 5.0 ms from IRQ rise | workqueue delay 2.6-3.2 ms in the host model plus the 4-sample level frame | 3.216 ms (35.7 %) |
| R10 | 2 | Every sample appears once on the UART, in order, with its own time from `fifo_times(t_wm_ms, n)` (10 ms period); T within 1.5 ms of the chip's push time; P and C exactly the compensation of the FIFO sample's raw pair | 1.5 ms; exact; once | 100 us quantum + 1 us ISR latency + floor-ms read gives at most 0.899 ms | T 0.897 ms (40.2 %) |
| R11 | 2 | Brown-out noticed within 50 ms, `FAULT POR` written once, sampling again within 100 ms of the brown-out | 50 ms; 100 ms | 10 ms status poll + UART line; reconfig + first conversion 5.8 ms; 50 ms is five polls, 100 ms is five more | 10.883 ms (78.2 %); 16.731 ms (83.3 %) |
| R12 | 2 | PROM CRC bad from boot: one `FAULT PROM` and no data line (same as R3) | exact | as R3 | all bad-PROM seeds |
| R13 | 2 | Chip answers 0xFF for the first 20 to 200 ms after boot: retry with no hang; first data line within 100 ms of the chip appearing | <= 100 ms | 2 ms retry + 3.8 ms reset wait + init + watermark 4 x 10 ms + drain | 49.445 ms (50.6 %) |

The reference margins are the `--runs 1000` output of `tm24.py` (section 5 has the table); all
are at least 25 % of their limit. No limit had to be moved. `fifo_times` is the only place the
10 ms period is reconstructed; R10's tolerance is 1.5 ms because `k_uptime_get` at the ISR
floors a phase uniform in 0..999 us, giving at worst 0.899 ms error.

## 4. Stimulus

The seed `TM_SEED` (default drawn by the harness, printed in results.json) draws everything the
firmware is not told. `tm24.draw(seed)`:

| Draw | Range | Notes |
|---|---|---|
| C1 | -12000 .. 12000 | pressure offset, signed 16-bit |
| C2 | +-50 .. 220 | pressure temperature coefficient |
| C3 | 150 .. 260 | pressure sensitivity |
| C4 | +-50 .. 900 | pressure-temperature cross coefficient |
| C5 | -500 .. 500 | temperature offset word |
| C6 | -300 .. 0 | temperature base |
| C7 | -45 .. -15 | temperature slope (always negative) |
| C8 | +-15 .. 40 | temperature second-order coefficient |
| C9 | +-300 .. 2000 | pressure second-order coefficient |
| C10 | -2500 .. 2500 | pressure zero offset |
| true pressure | mean 96000 .. 104000 Pa; tide amp 800 .. 2000 Pa, period 20 .. 60 s; wave 1 amp 100 .. 400 Pa, period 1.5 .. 4.0 s; wave 2 amp 100 .. 300 Pa, period 0.7 .. 2.0 s; phases 0 .. 2*pi | stays 93.3 .. 106.7 kPa, inside 900 .. 1100 hPa |
| true temperature | 1500 .. 3000 centi-degC at t=0; drift -20 .. 20 centi-degC/s | over 30 s 9.0 .. 36.0 degC, inside -5 .. 40 degC |
| prom_bad | 0.25 probability | one bit of the stored CRC bytes 22-23 flipped (bit index drawn); calibration words intact |
| 0xFF boot window | 20 .. 200 ms, always at level 2; level 1 ready at boot | reads return 0xFF, writes ignored |
| brown-out time | 8.0 .. 22.0 s, always at level 2 | deferred to the next CS rise if a frame is active; FIFO samples lost are logged |

Raw values are generated by inverting the datasheet formula from the true pressure and
temperature and the drawn calibration words, so `compensate` returns the true value within
+-2 Pa and +-2 centi-degC on every sample (`test_tm24.py`). The firmware sees no seed value.
Virtual lengths: level 1 ends at 10.0 s (100 data lines), level 2 at 30.0 s (about 2976 lines
after the brown-out clears the FIFO; 3000 without). The brown-out always happens at level 2; the
0xFF window always happens at level 2; bad PROM happens on 25 % of seeds at both levels. Fault
times are absolute from power-on, not anchored to the firmware's own actions; the only anchor is
that a brown-out during a frame resets the chip at the frame's CS rise so the model's state
stays coherent.

Accepted/rejected boundaries on offer:

| Rule | Accepted | Nearest rejected |
|---|---|---|
| Reset quiet (R1) | next frame at 3.700 ms or later | frame at 2.0 ms: ignored, MISO 0xFF |
| Identity (R2) | ID read returning 0x24 | no ID frame in log (mutant `no_id_check`) |
| PROM CRC (R3/R12) | `FAULT PROM` only on a bad PROM seed | bad CRC accepted, data printed |
| Busy (R4) | raw read at 5.400 ms after trigger | raw read at 0.2 ms: BUSY_READ, old sample |
| One frame (R5) | 7-byte raw frame | P in one frame, T in another (`two_frames`) |
| Period (R6) | schedule on absolute 100 ms periods | sleep 100 ms after the work (`sleep_after_work`: 107.9 ms) |
| Line time (R6) | T nearest ms of latch time | T at read time with fixed 10 ms wait (5.9 ms error) |
| Frame max/reserved (R7) | 7, 25 or 2-byte frames; reserved untouched | 120-byte frame; write 0x0E |
| Drain (R9) | one 25-byte frame per watermark | 4 frames of 7 bytes (`fifo_per_sample`) |
| Overrun (R8) | no `FIFO_OVERRUN` in 30 s | 200 ms poll leaves 20 samples for 16 (`overrun_ignored`) |
| Watermark time (R10) | T from the interrupt time | T from the drain time (`wm_time_at_drain`, 2.0-3.2 ms late) |
| POR (R11) | one `FAULT POR`, new sample within 100 ms | no check (`por_not_checked`); 200 ms resume (`por_resume_slow`) |
| 0xFF boot (R13) | first data <= 100 ms after 0xFF ends | one ID retry then stop (`no_retry`); 100 ms retry (`retry_slow_100ms`) |

## 5. Levels, checks and evidence

**Why the firmware cannot write the evidence.** The graded run checks read only `tm24.log`
(written by the trusted C# chip model) and `uart.log` (written by the harness line hook). Every
UART value is compared with the compensation of the raw pair in the model's `LATCH` or
`FIFO_POP` line, and the line's time with the model's virtual time. The firmware controls only
the UART text; the model knows the true raw words, frame boundaries, busy reads, reset and fault
times. `host-tests` and `build` are build-group checks outside the emulated run; `host-tests`
returns raw values from the participant's pure functions and is compared by `labkit.hostjudge`
(weight 1, in-process forgeable, as in CarpatSat and PinVault).

| Check | L | Group | W | Requirements | Evidence file and line kind | Participant can write? |
|---|---|---|---:|---|---|---|
| `build` | 1/2 | build | 1 | builds | compiler output | no (harness build) |
| `host-tests` | 1/2 | build | 1 | R3, R6, R10 pure functions | host suite raw values (`labkit.hostjudge`) | yes, weight 1 only |
| `reset-timing` | 1/2 | functional | 1 | R1 | `tm24.log`: `FRAME_START`/`FRAME_END` of the reset frame (`WRITE addr=0x0f value=0x5a`), next `CS_EDGE 0` gap >= 2800 us, no `IGNORED_FRAME` at boot | no (model) |
| `identity` | 1/2 | functional | 1 | R2 | `tm24.log`: a frame reading 0x00 with `BYTE ... rx=0x24` after reset and before PROM or control writes | no (model) |
| `prom-crc` | 1/2 | security | 2 | R3, R12 | `tm24.log`: PROM frame 25 bytes from 0x20, `LATCH`/`STATUS`; `uart.log`: `FAULT PROM` once and no `T=` line when `prom_bad` | UART text compared with model `prom_bad` |
| `busy-read` | 1 | robustness | 2 | R4 | `tm24.log`: `BUSY_START`, `BUSY_DONE`, no `BUSY_READ`; raw `FRAME_START` at least 4100 us after `BUSY_START`; trigger interval 100 +- 5 ms | no (model) |
| `raw-one-frame` | 1 | functional | 2 | R5 | `tm24.log`: one `FRAME_START` per sample with command 0x90 and `FRAME_END bytes=7`; `LATCH` count equals sample count | no (model) |
| `line-period` | 1 | functional | 2 | R6 period | `uart.log`: `t_us` of consecutive `T=` lines 100000 +- 5000 us; >= 90 % of expected lines | line timestamp hook; text |
| `line-values` | 1 | functional | 3 | R6 T/P/C | `uart.log` against `tm24.log` `LATCH` lines: P and C equal `compensate(latched)` exactly, T within 1500 us of latch time, one line per latch | UART text compared with model |
| `protocol` | 1/2 | robustness | 1 | R7 | `tm24.log`: no `RESERVED_WRITE`, no `FRAME_OVER`, no `BAD_CMD`; every `FRAME_END bytes<=97` | no (model) |
| `fifo-config` | 2 | functional | 1 | R8 | `tm24.log`: `WRITE addr=0x03 value=0x02` and `WRITE addr=0x02 value=0x12`; `CONT_START conv_us=5800 period_us=10000`; watermark `IRQ 1` edges at level 4 | no (model) |
| `fifo-drain` | 2 | functional | 2 | R9 | `tm24.log`: each `FIFO_READ_FRAME` is followed by `FRAME_END bytes=25` (24 data bytes), paired with a preceding `IRQ 1`; `FRAME_START` minus IRQ rise <= 5000 us; no frame reads a partial sample | no (model) |
| `fifo-overrun` | 2 | robustness | 2 | R8 no overrun | `tm24.log`: no `FIFO_OVERRUN` line and no STATUS bit 3; `FIFO_LEVEL` read never near 16 | no (model) |
| `fifo-samples` | 2 | functional | 4 | R10 | `uart.log` against `tm24.log` `FIFO_POP` lines: every popped sample appears exactly once and in order, P and C exact, T within 1500 us of the `t_us` in `FIFO_POP`; `FIFO_POP` count equals data line count | UART text compared with model |
| `por-recovery` | 2 | safety | 3 | R11 | `tm24.log`: `BROWNOUT` time; `uart.log`: exactly one `FAULT POR` within 50000 us of it and before any new data line; next `FIFO_PUSH` within 100000 us; `STATUS_CLEAR por=1` | UART text compared with model |
| `boot-retry` | 2 | robustness | 2 | R13 | `tm24.log`: frames during the 0xFF window, no hang and a valid `rx=0x24` after it; first data line `t_us` minus the window end <= 100000 us; `run-completes` still ends | UART text and model |
| `run-completes` | 1/2 | build | 1 | run ends by itself | Renode rc 0, script end marker, model last line | no (harness) |

Weights: level 1 = 1+1+1+1+2+2+2+3+1+1 = 15; level 2 replaces/adds FIFO checks: 1+1+1+1+2+2+1+2+2+4+3+2+1 = 23. Starter baseline: `build`, `host-tests` on the given empty stubs fail host-tests unless stubs return fixed wrong values; build only, to be measured. A silent or wrong driver fails every run check that needs a positive fact. Void rules follow the contract: `run-completes` needs Renode rc 0, the script end marker and the model's last line; a truncated `tm24.log` or `uart.log` is void.

How the gate items (a) to (m) are met by the scenario build:
- (a) size: L1 170 and L2 175 typed lines from each level's starter to its reference, both
  under 250 (estimated from the reference driver; build task 3 measures typed lines).
- (b) evidence table: this table has the evidence-source and participant-writable columns for
  every check; `docs/SCENARIO.md` copies it and `scenario.yaml` lists every check id.
- (c) mutants: `EXPECTED` has both level sections; every mutant row is killed by the named run
  check at every seed (bad-PROM mutants at the bad-PROM setting), no mutant is host-only:
  pure value mutants also fail the target `line-values`/`prom-crc`/`fifo-samples` because the
  same C functions run in post-built firmware; `host-tests` is a graded check named in `always`
  where it is the only kill for a host-only row, and none needs the class.
- (d) host/target split: no mutant patch uses `__arm__`; the pure functions are identical on
  host and target; mutant patches change the C in `src/tm24.c`.
- (e) void runs: validator uses `labkit` 1.2.0+ from the base image tag and calls
  `infrastructure_error` on its own failures.
- (f) baseline: `scenario.yaml` declares `baseline` per level (`build` only, measured on the
  starter); the starter is not a red-suite trick.
- (g) ceiling/floor: persona round after the gate; the statement gives the datasheet, not the
  driver; level 1 is rule-following from a datasheet, level 2 adds FIFO timing and faults.
- (h) margins: `docs/margins.json` is written from reference runs on the scenario image; the
  host table already has every timed limit at 31.7 % or more, all above 25 %; counted limits
  (overruns = 0, FAULT lines = 1) have their reason and five solutions or a tolerance.
- (i) sandbox: the harness uses `labkit.sandbox`; `trusted-inputs` is a check; the host suite
  runs as a user that cannot read `tm24.py`, expected values or the reference.
- (j) end of run: the harness uses `labkit.completion` and `run-completes` is a check; the
  starter passes `run-completes`.
- (k) image = commit: the Dockerfile builds the scenario tag from the judged commit; the
  reference is not in the participant image.
- (l) runs on the image: reference passes, starter fails (baseline only), every mutant row is
  run at two seeds (a bad-PROM seed and a good seed for the PROM rows) and does what EXPECTED
  says; base image and labkit tags recorded.
- (m) repeatable: one machine, so no multi-machine serial-execution file is needed; two
  reference rows at the same seed compare `tm24.log` and `uart.log` byte for byte (no wall
  clock, path or run id in them); `scenario.yaml` `evidence_files: ["tm24.log", "uart.log"]`.

Host study output (`tm24.py --runs 1000`, wall 0.48 s) in brief: pure mutants 18, worst share
1.000; largest intermediate 2,372,928,114,107 (42 magnitude bits, 43 signed bits), smallest
224,499 (18 magnitude bits); per-seed largest needs 35..42 signed bits (32-bit fails on 1000 of
1000 seeds); margins 31.7 % to 94.0 %. The three datasheet examples are asserted against
`DATASHEET.md` by `test_tm24.py` (14 tests pass).

## 6. Mutants (EXPECTED written before any run)

All pure mutants are in `tm24.py`; their share is over 1000 seeds (wrong value on a seed if
any of 3 samples differs; CRC and FIFO-time mutants on the seed's PROM and t_wm). "Run check"
rows are driver changes; they are not in the host table unless pure. Every pure share is
1.000; the 32-bit intermediate mutant fails on 1000 of 1000 seeds while the calibration ranges
keep the result inside 93602..106308 Pa and 908..3560 centi-degC (inside 900-1100 hPa and
-5..40 degC); the stop condition (99 %) is not reached. Counts: level 1 26 mutants (14 host
pure, 12 run-only); level 2 33 mutants (18 host pure, 15 run-only). Worst host share 1.000.

**Level 1**

| # | Mutant | Requirement broken | Killed by | Host share |
|---:|---|---|---|---:|
| 1 | `comp32` 32-bit intermediates | R6 values | `line-values` (and `host-tests`) | 1.000 |
| 2 | `comp_no_temp2` drop C8 term | R6 values | `line-values` / `host-tests` | 1.000 |
| 3 | `comp_no_ptemp` drop C9 term | R6 values | `line-values` / `host-tests` | 1.000 |
| 4 | `comp_no_cross` drop C4 term | R6 values | `line-values` / `host-tests` | 1.000 |
| 5 | `comp_swap_pt` T and P swapped | R6 values | `line-values` / `host-tests` | 1.000 |
| 6 | `comp_raw_unsigned` raw 24-bit not sign-extended | R6 values | `line-values` / `host-tests` | 1.000 |
| 7 | `comp_cal_unsigned` cal words unsigned | R3/R6 values | `line-values` / `host-tests` | 1.000 |
| 8 | `comp_temp_tenths` temperature in 0.1 degC | R6 values | `line-values` / `host-tests` | 1.000 |
| 9 | `comp_identity` raw printed as P | R6 values | `line-values` / `host-tests` | 1.000 |
| 10 | `crc_span20` CRC over 20 bytes | R3 CRC | `prom-crc` / `host-tests` | 1.000 |
| 11 | `crc_include_crc` CRC over 24 bytes | R3 CRC | `prom-crc` / `host-tests` | 1.000 |
| 12 | `crc_init0` init 0x0000 | R3 CRC | `prom-crc` / `host-tests` | 1.000 |
| 13 | `crc_reflected` CRC-16/ARC | R3 CRC | `prom-crc` / `host-tests` | 1.000 |
| 14 | `crc_byte_sum` byte sum | R3 CRC | `prom-crc` / `host-tests` | 1.000 |
| 15 | `no_soft_reset` skip reset frame | R1 | `reset-timing` | - |
| 16 | `reset_nowait` next frame at 2.0 ms | R1 | `reset-timing` / data lost | - |
| 17 | `no_id_check` no CHIP_ID read | R2 | `identity` | - |
| 18 | `no_wait` reads at 0.2 ms while busy | R4, R5 | `busy-read` (old sample) | - |
| 19 | `fixed_wait_10ms` waits 10 ms, T at read time | R4, R6 T | `line-values` (5.9 ms T error) | - |
| 20 | `sleep_after_work` sleep 100 ms after work | R6 period | `line-period` (107.9 ms) | - |
| 21 | `two_frames` P and T in two frames | R5 | `raw-one-frame` | - |
| 22 | `hardcoded_cal` example cal instead of PROM | R3/R6 values | `line-values` | - |
| 23 | `prom_crc_unchecked` no CRC check | R3/R12 | `prom-crc` on bad-PROM seeds | - |
| 24 | `reserved_write` writes 0x0E | R7 | `protocol` | - |
| 25 | `frame_oversize` 120-byte frame | R7 | `protocol` (`FRAME_OVER`) | - |
| 26 | `wrong_period_110ms` line period 110 ms | R6 period | `line-period` | - |

**Level 2** (the 14 pure rows 1-14 apply again to the level 2 functions; rows 15-18 are the
level 2 pure FIFO-time rows; then 15 run-only driver changes)

| # | Mutant | Requirement broken | Killed by | Host share |
|---:|---|---|---|---:|
| 1-14 | same 9 compensation and 5 CRC rows as level 1 | R6/R10 values, R3 | `fifo-samples` / `prom-crc` / `host-tests` | 1.000 each |
| 15 | `fifo_times_reverse` newest first | R10 order | `fifo-samples` / `host-tests` | 1.000 |
| 16 | `fifo_times_period9` 9 ms period | R10 T | `fifo-samples` / `host-tests` | 1.000 |
| 17 | `fifo_times_all_now` every sample at t_wm | R10 T | `fifo-samples` / `host-tests` | 1.000 |
| 18 | `fifo_times_shift2` shifted by drain latency | R10 T | `fifo-samples` / `host-tests` | 1.000 |
| 19 | `fifo_per_sample` drains 1 sample per frame (4 frames) | R9 one frame | `fifo-drain` | - |
| 20 | `overrun_ignored` 200 ms poll, overrun flag ignored | R8 no overrun | `fifo-overrun` (20 samples for 16) | - |
| 21 | `wm_time_at_drain` T from drain time | R10 T | `fifo-samples` (2.0-3.2 ms late) | - |
| 22 | `fifo_out_of_order` batch printed newest first | R10 order | `fifo-samples` | - |
| 23 | `fifo_drop_one` drains 3 of 4 | R10 once | `fifo-samples` | - |
| 24 | `fifo_dup_last` last sample printed twice | R10 once | `fifo-samples` | - |
| 25 | `por_not_checked` ignores POR_SEEN | R11 | `por-recovery` (no FAULT POR, no resume) | - |
| 26 | `por_print_always` never clears POR, prints every poll | R11 once | `por-recovery` (more than one FAULT POR) | - |
| 27 | `por_resume_slow` reconfigures 200 ms later | R11 resume | `por-recovery` | - |
| 28 | `prom_crc_unchecked` no CRC check at level 2 | R12 | `prom-crc` on bad-PROM seeds | - |
| 29 | `bad_prom_no_fault` prints no FAULT PROM | R12 | `prom-crc` | - |
| 30 | `no_retry` stops after 0xFF ID | R13 | `boot-retry` (no data) | - |
| 31 | `retry_slow_100ms` retries every 100 ms | R13 100 ms | `boot-retry` (data ~140 ms after appearance) | - |
| 32 | `irq_not_used` polls FIFO every 25 ms, INT disabled | R8, R9 | `fifo-config`, `fifo-drain` | - |
| 33 | `retry_hangs` infinite loop on 0xFF | R13 no hang | `run-completes` (no end marker) | - |

Starter shortcuts (in no mutant count): level 1 starter prints nothing, fails every run check;
level 2 is the level 1 solution with FIFO and fault handling missing, fails `fifo-config`,
`fifo-drain`, `fifo-samples`, `por-recovery`, `boot-retry`. Accepted, must pass: a driver that
reads FIFO_LEVEL before each drain, a driver that waits 10 ms after the single-shot trigger and
reports the table's completion time, a driver that drains after every sample (watermark 1 is
not possible on the fixed chip, but draining FIFO when level is 4 only is required).

## 7. Interface the student must not change

`include/tm24.h` (harness-owned copy replaces the participant's before the build and the host
suite compiles the participant `src/tm24.c` against it):

```c
#define TM24_CHIP_ID 0x24
struct tm24_reading { int32_t p_pa; int32_t t_centi; };

/* CRC-16/CCITT-FALSE over the 22 bytes of the PROM before the CRC field */
uint16_t tm24_prom_crc(const uint8_t prom[22]);

/* datasheet section 9, signed 64-bit intermediates allowed */
struct tm24_reading tm24_compensate(int32_t p_raw, int32_t t_raw, const int16_t cal[10]);

/* sample times in ms of n FIFO samples drained at watermark time t_wm_ms, oldest first */
void tm24_fifo_times(int32_t t_wm_ms, int n_samples, int32_t out_ms[16]);
```

`main.c` (given) sets up SPI1, the CS GPIO PA4, INT on PA0/EXTI0/NVIC line 62 and USART2, then
calls `tm24_run(void)` which the participant implements in `src/tm24.c`; it must not return
before the end of the run. The board overlay (`boards/tm24_spi.overlay`) fixes SPI1 mode 0,
1 MHz, 8-bit, CS software-controlled, and UART 115200; the harness replaces `tm24.h`, `main.c`
and the overlay, so changing them in the image does not change the grade. The register header
`include/tm24_regs.h` is the datasheet map in constants and is also harness-owned. The R10
tolerance and the `uart.log` line format are part of this contract.

## 8. Cost and build order

| Measure | Estimate | From |
|---|---|---|
| Machines | 1 STM32F4 | section 2 |
| Virtual time | 10 s L1, 30 s L2 | section 4 |
| Renode wall | about 13 s L1, about 39 s L2 | spike `drv01-q7b`: 39.03 s wall for 30 virtual s of 3000 10 ms transactions; one model timer set gives about the same load |
| Zephyr build | about 25 to 35 s (single STM32 app) | PinVault/GhostTag builds; measure in step 1 |
| Whole evaluation | about 90 to 120 s at L2 under the 300 s contract | Renode + build + host suite + validator |
| Memory peak | about 1.0 GiB (spike 0.86 GiB Renode, 0.97 GiB pod including build) | `drv01-q7b`; request 2 GiB |
| Host model study | 0.48 s for 1000 seeds | `tm24.py --runs 1000` |

Build steps (one worker each; the same five-stage order as CarpatSat):

| # | Task | What is proven at its end |
|---|---|---|
| 1 | `TM24.cs` (registers, PROM, timers, FIFO, IRQ, reset/FF/brown-out), `.resc` with CS GPIO and INT, smoke firmware, measurement script | the three measurements of section 9 pass: SPI frames and CS edges, IRQ-to-drain latency and reset/busy timing, deterministic 30 s run wall/memory |
| 2 | seed generator `gen_seed.py` from `tm24.draw`, trusted evidence parser, validator skeleton, host suite runner | 1000 seeds inside section 4 ranges; model log has every line kind; `tm24.py` numbers match the C# model on 20 seeds; truncated log is void |
| 3 | reference driver both levels, host suite for `tm24_*` pure functions | R1-R13 pass on 40 seeds, all margins >= 25 %, typed lines <= 250 per level, host suite red ends run before Renode |
| 4 | image, entrypoint, starter, `problem.md`, at least 8 hints, instructor notes, `scenario.yaml`, `docs/SCENARIO.md` | reference passes; starter passes `build` only (declared baseline); no answer in participant surface; labkit sandbox/completion/trusted-inputs; two reference runs byte-identical |
| 5 | mutants of section 6 at two seeds per row, matrix, gate and persona round on level 1 | every mutant row killed by its named check at every seed; EXPECTED matches; gate green; persona round written up |

## 9. Risks, what the spike settled, what the first build step must measure

**Settled by the spike (`factory/spikes/driver-probe`, `drv-spike`).** A C# peripheral compiled
at run time works; `ISPIPeripheral.Transmit`/`FinishTransmission` and `IGPIOReceiver.OnGPIO`
are the interfaces; Zephyr's STM32 SPI driver does not call `FinishTransmission`, so CS must be
a GPIO wired through the `gpioPortA: { 4 -> tm24_cs@0 }` map form; a level IRQ on NVIC line 62
works with 101 us latency; `LimitTimer` one-shot and periodic timers give the 8.2 ms busy end,
10 ms FIFO push and overrun exactly, with byte-identical two-run logs; one machine for 30
virtual s of 3000 10 ms transactions costs 39.03 s wall and 0.86 GiB. The SPI/I2C model cannot
see bus speed and clock stretching or byte refusal is not representable (I2C); none is used by
the TM24 design (SPI mode 0, max 1 MHz stated, not observable).

**Not settled; first build step must measure these three before the rest is built.**
1. **SPI frame shape with Zephyr 4.4.1 SPI1 at 1 MHz.** Does every Zephyr `spi_write`/`spi_read`
   call become exactly one CS-low frame with one `CS_EDGE 0`, the right number of `BYTE`s and
   one `CS_EDGE 1`? Measure a 7-byte raw frame, a 25-byte PROM frame and a 25-byte FIFO drain
   frame (command 0x85 + 24 dummy bytes), and confirm Zephyr does not split a frame or insert
   extra bytes and that the 97-byte maximum and 4.1/5.8 ms conversion windows appear at the
   expected virtual times. If Zephyr splits or repeats, the model framing or the driver's CS
   handling is adjusted before any check is written.
2. **Interrupt-to-drain latency and ISR timestamp phase.** Measure `IRQ 1` raise to the first
   `CS_EDGE 0` of the FIFO_LEVEL/FIFO_DATA frame over a full 30 s run, and the phase of the
   ISR's `k_uptime_get()` against the model's `FIFO_PUSH` time; the host margin uses 2.6-3.2 ms
   delay and 1.5 ms T tolerance. Record min, median and max; if the latency or floor-ms error
   does not fit, move the 5.0 ms deadline (not the 1.5 ms tolerance) and re-run `tm24.py`, or
   change the reference to drain after a shorter work path.
3. **Determinism, wall time and memory of the full 30 s level-2 run**, plus reset quiet 2.8 ms
   and busy-read timing from the C# model's `LimitTimer`: two identical runs give byte-identical
   `tm24.log` and `uart.log`; Renode wall is under 300 s and memory under 2 GiB with 3000 UART
   lines; the brown-out injects `BROWNOUT` once and the 0xFF boot window is visible for its
   drawn 20 to 200 ms; the model logs exactly `FIFO_PUSH`/`FIFO_POP` pairs with no overrun.

Other risks: the 30 s level 2 run prints about 3000 UART lines (about 7.8 s of serial time at
115200 baud, 26 % of the run; the reference blocks on print for 2.6 ms per line and still meets
the 5 ms drain deadline because four lines take 10.4 ms between drain starts, but a
participant who prints slowly could lose a drain; the statement gives the line format and
says print promptly). SPI clock cannot be measured by the model. The brown-out is deferred to
CS rise when it lands inside a frame; the statement says a brown-out resets the chip and the
FIFO loses undrained samples (logged). Zephyr's tick rounding could add up to 0.5 ms to T if
the implementation uses a 1 ms tick; the 1.5 ms tolerance leaves 0.9 ms for the floor error
plus that tick if the board uses 2 kHz or a 100 us tick; builder measures the actual tick in
step 1 and if the tick is 10 ms the reference uses `k_cycle_get_32` or the tolerance moves.

**Level 3 sketch (half a page, not built).** Two directions, either alone is a level 3:
(a) Low-power standby between bursts, graded by the chip's own active-time counter: add
`ACTIVE_US` (32-bit, read-only, reserved address 0x06) to a later TM24 revision, incrementing
by the conversion time of every completed conversion and clearing on soft reset; the firmware
must keep the UART line rate (one line per 100 ms in level 1, one per sample in level 2) while
spending at most 40 % of virtual time in conversions (for example single-shot only every
400 ms and interpolating nothing is not allowed; rather, continuous mode offers no standby,
so the student schedules single-shot bursts of 4 samples at OS=64 then standby, and the check
reads `ACTIVE_US` from the model log against elapsed virtual time, plus values still matching
the tide profile at the line times). The model's `LimitTimer` can count active time exactly;
grading is exact from `tm24.log`. (b) A second TM24 on the same SPI bus with a second CS GPIO
and second INT line: the firmware must serve both chips in the same 100 ms schedule (level 1)
or interleave two FIFOs and interrupts (level 2), with one UART line stream tagged by chip
(`T= P= C= ID=`); the model logs each chip's frames separately and the check requires no
missed deadline on either chip and no frame longer than 97 bytes. The first is smaller and
reuses the existing chip with one added counter; the second tests bus sharing and two
interrupt lines and needs a second GPIO wiring proven first.