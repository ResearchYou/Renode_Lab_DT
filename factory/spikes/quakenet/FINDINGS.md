# QuakeNet spike, part 2: RESD, clock drift, late boot, cost (qn-sp3b, continuation of qn-sp3)

Image `renode-lab/base:zephyr4.4.1-renode1.16.1`, board `stm32f4_disco`, fork of `probe/` (the
three probe fixes plus the RESD row and word-sized I2C access, see below). Every number here
comes from a cluster run named next to it. Status: Q1 known, Q2..Q5 in progress.

## Q1 (from the probe, known before this spike)

Runs qn-lis-probe1..11: the stock `Sensors.LIS2DW12` does not work with `STM32F4_I2C`;
`LIS2DW12Bus.cs` fixes it (FinishTransmission on STOP, restart of the address phase, INT1
pulse at `DrdyHz`). `extra.conf` must set `CONFIG_I2C_STM32_INTERRUPT=n`. WHO_AM_I passes,
the trigger fires 100 per virtual second, `FeedAccelerationSample 0.5 -0.25 1.0 400` reads
(4.900500, -2.450250, 9.801001) m/s^2 (g, 4096 LSB per g), 0 g before a feed. 2.3 virtual s
took about 20 s wall, about 7.6 wall s per virtual s. RESD layout: reviewer runs cz-qn-resd1/2,
byte-identical to `csv2resd.py`; the stock feed cannot work through the wrapper, `PlayResd`
does (see `probe/README.md`).

## Measurements

### The node firmware did not sense anything at first (runs qnsp3b-const1..3)

Mode 1 logged `BOOT` and then nothing: no sample, the USART2 log file empty, `DrdyPulses` at
0. In the console:

    [WARNING] sysbus: [cpu: 0x8004B20] WriteDoubleWord to non existing peripheral at 0x8, ...
    [WARNING] sysbus: [cpu: 0x8005xxxx] WriteDoubleWord to non existing peripheral at 0xFFFFFFFF, ...

Reading the I2C1 registers and `LIS2DW12Bus.cs` (probe run qnsp3b-look8, below) gave the cause:
the Zephyr driver uses `i2c_write_read`/`i2c_burst_read`, which Zephyr 4.4 always sends through
the **blocking** `i2c_transfer`, so STM32F4_I2C hands the peripheral **4-byte words** and the
wrapper's byte-only `Write`/`Read` never saw a register address. `probe/LIS2DW12Bus.cs` now
also splits word/dword accesses into bytes (also recorded in `probe/README.md`).

### Root cause of the empty log, from the reviewer (runs cz-qn-node1..10)

`node/CMakeLists.txt` called `project()` before `find_package(Zephyr)`. CMake then used the
host toolchain (objcopy could not read the ELF) and the resulting firmware hung in kernel init.
Fixed to `find_package(Zephyr)` first; `run_spike.sh` now builds once and stops on an error.

### Step 1: units, busy waits, smoke (runs cz-qn-fix1..4)

- cz-qn-fix1: build failed, `K_BIT` is not a Zephyr macro (it is `BIT()`). Fixed.
- cz-qn-fix2: build exit 0, 0 warnings, `CONFIG_CORTEX_M_SYSTICK=y`, `CONFIG_POLL=y`. The
  scratch script created its directory too late.
- cz-qn-fix3/fix4, 2 virtual s, n3 mode 3 for 2 s and n1 mode 1 fed the 1 g constant
  `(500000, -250000, 1000000)` ug for 2 s, `--mem 4Gi`: build exit 0, no monitor error.
  n3: `BOOT mode=3 t=2206`, `I t=1002215` (one per second). n1: `BOOT mode=1 t=2923`, then
  200 `A` lines, `DrdyPulses` 200, every sample after k=0 reads `x=4900500 y=-2450250
  z=9801001` micro-m/s^2 (k=0 at t=5901 reads 0, the wrapper had not applied the first sample
  yet). 4.9005 / -2.45025 / 9.801001 m/s^2 is the reviewer's probe value: the micro-m/s^2
  print is right. Wall 19.4 s for 2 virtual s with two machines; peak memory 1.12 GB.
  Warning flood left: 404 `i2c1: Tried to read from an empty fifo` per sample plus STM32F4
  SVD register warnings (EXTICR1, I2C offset 0x21), 1633 lines in total.

(Q2 and later follow)

### Step 2: Q2 RESD (runs cz-qn-resd1, cz-qn-resd2)

- cz-qn-resd1: after the fix the build passes, but the analysis queries failed
  (`sysbus.i2c1.acc sysbus.i2c1.acc DrdyPulses`, the generator prefixed them twice). Fixed;
  the run also showed the wall time problem below.
- cz-qn-resd2 (181.9 s wall, 1.95 GB peak): `PlayResd` fed the 10 s pattern, mode 1 printed
  1100 `A` lines plus the 1 s after the file. The `.resc` write/read (all little-endian) is
  exact: x is the 100 mg 1 Hz sine plus a 4 LSB zigzag, the print gives exactly
  `lsb14 * 9.801001 / 4096` with lsb14 = 4 * trunc, z is 1000/1050 mg (+2 LSB to keep the
  zigzag peak inside 2 g), 0 mismatches; after the end the last sample is held.
- **In-order, once each: NOT held.** The firmware prints in BFS order with fresh values, so the
  plan's monotone counter pattern gets 549 "down" steps where its own zigzag says "up". Also
  `y_front = 2a - a_next + 4` of the plan sometimes lands on the saturation limit (0 or 4095)
  and truncates to 0. cz-qn-resd2 decoded by wall time shows 1100 lines, 0 skips, 0 repeats.
  A time-based decoder finds my own doubled/lost-line mutants, but not crosstalk with the I2C
  driver's latency; a pattern that can tell "doubled sample" from "late sample" is open.
- Offset of `t - k * 10 ms` at 100 Hz printing: mean 1684.8 us, min 1461, max 5901 us. The
  wrapper applies a sample only on its own 10 ms tick, so the file timing is not reproduced.
  A clean 2 virtual s at DrdyHz 1 (no printing) is needed to separate apply jitter from
  print latency.
- Time: 1100 printed samples and 11 virtual s took 181.9 s wall (16.5 wall s per virtual s).

### Step 2b: wrapper fix, determinism, print cost (runs cz-qn-open1, cz-qn-resd5..12)

- The wrapper's `ReadBytes` split its `inner.Read()` into the chunks it asked for, so every
  word read logged `Tried to read from an empty fifo` (about 4 per sample; 4006 in 10 s). Doing
  `return inner.Read(count)` once (one line) leaves the output byte-identical (v0single ==
  v1single, md5 61ef59bcd460, both 1000/1000 `A` lines). That fix is now in
  `probe/LIS2DW12Bus.cs`; it also removes 808 kB of console warning text per sensor second.
  Speedup is small in the run (v0 2 machines 49.5 s wall, v1 45.7 s) because most time is
  elsewhere (see below).
- Determinism, row f (2 machines, 3 s): NOT byte-identical. Three runs of the same `.resc`
  differ at the second `C` line (`t=1002914`, `1003010`, ...): the 1 s `k_timer` jitters and the
  quiet sum is 0. Post-loading noise (~50-200 ms) makes BOOT `t` differ as well.
- Print cost per line, 0.5 virtual s, same firmware: idle 200k instructions, with samples
  (incl. the I2C transaction) 6.44M, LOG_INF instead of printk (immediate mode, no SEGGER
  formatting) 50 lines in 8.3 s. The instruction-count deltas came out negative because part
  of the log backend runs outside the machine clock, so the ratio alone is reported.
- **Measured speed is unstable across runs** (1.95-3.05 GB peak memory for the same 11 s run,
  181-204 s wall), so Q5 wall rows are the weakest numbers here.

### Q2 answer (cz-qn-resd2, wall-time decoder)

1100 lines for 1100 file samples, 0 skips, 0 repeats, `t - k*10 ms` 1684.8 us mean
(1461-5901 us), after the end the last sample is held (10 lines). The in-order/once claims
hold against the wrapper's own playback; whether they hold against the driver's latency
is open until a safe in-log marker exists.

### Tests (review)

`tests/test_resd.py` and `tests/test_analyze.py`, 17 tests, pass (cz-qn-tests2). The worker was
rewriting `resd.parse` when its time ran out; the review fixed it: `data_size` counts the
start time, the period and the samples (16 + 12 n), not the metadata size field between them,
which is what the writer and the image's `csv2resd` produce (the 57-byte vector), and the
block list was never initialised. `k.awk` is the hand-checked loss/repeat detector.

## Review: determinism and cost (run cz-qn-det1, `det_probe.sh`)

Row f (two machines, mode 2: the sensor read at 100 Hz, nothing printed per sample), 3 virtual
s, three runs of each variant in one job:

| variant | md5 of the two logs over 3 runs | wall s per run |
|---|---|---|
| A: as qn-sp3c ran it (tickless kernel, no serial execution) | 3 different | 32.1 / 35.9 / 32.5 |
| B: + `emulation SetGlobalSerialExecution true` | identical | 143.4 / 142.3 / 144.4 |
| C: B + fixed tick (`CONFIG_TICKLESS_KERNEL=n`, 2000 Hz) | identical | 158.7 / 144.6 / 139.1 |

- **The non-determinism of 2b is the missing serial execution.** `gen_resc.py` never sets it;
  with it every run is byte-identical, with or without the fixed tick.
- **Serial execution makes the polled-I2C sensor path very expensive:** about 47 wall s per
  virtual s for two sensor machines, against about 11 in parallel. Eight machines for 72
  virtual s are out of reach with this sensor path. The cost is the polling I2C driver
  (`CONFIG_I2C_STM32_INTERRUPT=n`): 2b measured 6.44 M instructions per 0.5 virtual s with
  sampling against 0.2 M idle.
- Next (qn-sp4): a cheaper sensor path, each measured with serial execution: the LIS2DW12
  FIFO read in bursts (25 samples per transaction), the interrupt-driven I2C driver, or a
  memory-mapped C# accelerometer fed from the RESD file (the UnderDeck spec's route).

## qn-sp4: sensor path

Same machine (`stm32f4_disco`), `emulation SetGlobalSerialExecution true` in every run
(`gen_resc.py`). Baseline from qn-sp3b review run cz-qn-det1: 2 sensor machines, mode 2, 3
virtual s: 143.4 / 142.3 / 144.4 s wall, identical logs, about 47 wall s per virtual s. The
qn-sp4 runs (ids `qn-sp4-*`) fill the rows below; anything not yet in a qn-sp4 run is marked
"not measured".

Everything below is from the batch run `qn-sp4-table2` (5 virtual s for q1, q1-idle, q4-4,
q4-7; 2 virtual s for q2 and q3; two runs of each row, cpu 4, mem 6Gi, peak 1.58 GB, 305 s
wall), except where another run is named. `wall s per virtual s` is derived from the console
timestamps in that log (TAG of run n+1 minus TAG of run n, minus ~1.5 s of analysis between
them, divided by the virtual seconds); the `ROW` lines of `results/table.txt` were cut off the
lab log at 32 kB, so the numbers carry that rounding. `ExecutedInstructions` is the sum over
machines of the `sysbus.cpu ExecutedInstructions` query after the run.

Q1 (baseline and unit cost, run qn-sp4-table2, mode 2 from qn-sp4-q1-6): sensor path mode 1
(every sample printed, 500 lines) 1 machine, 5 virtual s: about 7.7 wall s per virtual s,
104,073,349 instructions in total for 500 samples = 208,147 instructions per sample. Mode 2
(quiet, `qn-sp4-q1-6`): 20.0 and 18.2 wall s per virtual s for the same 5 s, 104,079,000
instructions (same order). Mode 3 idle (`q1-idle` row): about 1.5 wall s per virtual s,
229,227 instructions for 5 virtual s (no samples); this is the floor. Determinism: the mode 2
quiet row was byte-identical in its two runs (`qn-sp4-q1-6`, md5 85fedc74cf174fa2cb); the mode 1
row (every sample printed) and the other rows differ (md5-differ), identical = no in the table.
Q2 (LIS2DW12 FIFO, run qn-sp4-table2): `Sensors.LIS2DW12` in Renode 1.16.1 has **no FIFO**: the
stock model ignores FIFO_CTRL (0x2E), FIFO_SAMPLES (0x2F) and CTRL4_INT1 bit 5 (0x1D), and its
INT1 fires on data ready only (probe run qn-lis-probe1..11). The wrapper `probe/LIS2DW12Bus.cs`
now keeps a 32-sample FIFO itself (`Fifo*` members: FIFO_CTRL 0x2E, FIFO_SAMPLES 0x2F, CTRL4
0x1D bit 5 routes the watermark to INT1, OUT_X_L 0x28 serves n x 6 bytes). Mode 6 (raw
`i2c_reg_write_byte_dt` FIFO_CTRL = 24<<5 | continuous, CTRL4 = FTH, GPIO ISR on PB0) ran 199
samples over 2 virtual s at about 8.7 wall s per virtual s, 42,311,243 instructions (212,620
per printed sample). Wrong: the ISR drains the FIFO one sample per 10 ms DRDY tick and the
first published sample is index 1 (the check reports 199 index errors, first index 1); the
burst path is written but not yet right, so the samples-ok column is no.
Q3 (QnAccel, run qn-sp4-table2; IRQ line 62): `QnAccel.cs` at 0x50001000 (namespace
`Antmicro.Renode.Peripherals.Miscellaneous`, `IDoubleWordPeripheral, IKnownSize`), GPIO IRQ wired
`{ IRQ -> nvic@62 }`, firmware `IRQ_CONNECT(62, 2, qn_isr, NULL, 0)`, one LimitTimer on
`machine.ClockSource` (period 10 ms, first tick at StartMs 1000), 32-sample FIFO, level IRQ at
25 samples, registers CTRL 0x00, X 0x04, Y 0x08, Z 0x0C (reading Z pops), COUNT 0x14 (reading
drops the IRQ), PERIOD 0x18. Mode 7: ISR drains the FIFO into a 64-entry ring, thread prints.
1 machine, 2 virtual s: 75 samples printed (of 100; the last burst is not drained before the
end), 0 index errors, 0 value errors, 0 gaps, 0 repeats, in order once: yes. About 2.5 wall s
per virtual s, 11,764,308 instructions (156,857 per printed sample). The rows q4-4 and q4-7
confirm the same check on every machine (375 samples each, in order once yes).
Q4 (scale, QnAccel, run qn-sp4-table2): 4 sensor machines, 5 virtual s: about 3.8 wall s per
virtual s, 375 samples per machine, all checks ok, 11.8 M instructions per machine. 7 sensor
machines + 1 idle, 5 virtual s: about 9.2 wall s per virtual s, 375 samples per machine, idle
machine 0 samples (as expected), peak memory 1.58 GB for the whole table run (6Gi limit). Two
runs of each row: not identical (the `t` timestamps differ). 72 virtual s estimate: 4 machines
= 72 x 3.8 ≈ 274 wall s; 7+1 = 72 x 9.2 ≈ 662 wall s (about 11 min), both inside 5 minutes for
4 machines only.

Recommendation for the QuakeNet spec: the memory-mapped `QnAccel` sensor path (mode 7), because
the polled I2C path costs 8-20 wall s per virtual s per machine and the LIS2DW12 FIFO needs a
wrapper that is not yet producing correct bursts. With QnAccel, 8 machines at about 9 wall s per
virtual s fit 72 virtual s in ~11 min wall (and 4 machines in ~4.5 min); a scenario run of 5
minutes fits about 32 virtual s with 8 machines. Note: the 375/500 sample count (the last
un-drained FIFO) must be fixed before the spec relies on every sample being delivered.

### qn-sp4 table

| path | machines | wall s per virtual s | instructions per sample | peak GiB | identical | samples ok |
|---|---|---|---|---|---|---|
| i2c polled (mode 1, every sample) | 1 | ~7.7 | 208,147 | 1.58 (whole run) | no | n/a (mode 1, 500/500 lines) |
| i2c polled quiet (mode 2) | 1 | 18.2-20.0 | 208,158 | 1.58 (whole run) | yes (qn-sp4-q1-6) | n/a |
| idle (mode 3) floor | 1 | ~1.5 | 0 (229,227 per 5 s) | 1.58 | no | n/a |
| i2c FIFO (mode 6) | 1 | ~8.7 | 212,620 | 1.58 | no | no (index off by one, 199 lines) |
| QnAccel (mode 7) | 1 | ~2.5 | 156,857 | 1.58 | no | yes (75 lines of 100) |
| QnAccel (mode 7) | 4 | ~3.8 | 31,371 (11.8 M per machine / 375) | 1.58 | no | yes (375 lines each) |
| QnAccel (mode 7) + idle (mode 3) | 7+1 | ~9.2 | 31,371 | 1.58 | no | yes (375 lines each) |

## Review: per-machine drift is set in Hz, not ppm

`gen_resc.py:78` wrote `sysbus.nvic Frequency {NOMINAL_HZ + drift_ppm}` (fixed in review): 180 "ppm" added
180 Hz to 168 MHz, about 1.07 ppm. It is now `NOMINAL_HZ * (1 + ppm / 1e6)` (Q3 was not
measured, so no number depends on it yet).
