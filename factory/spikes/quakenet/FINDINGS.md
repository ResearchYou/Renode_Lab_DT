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

## Review: per-machine drift is set in Hz, not ppm

`gen_resc.py:78` wrote `sysbus.nvic Frequency {NOMINAL_HZ + drift_ppm}` (fixed in review): 180 "ppm" added
180 Hz to 168 MHz, about 1.07 ppm. It is now `NOMINAL_HZ * (1 + ppm / 1e6)` (Q3 was not
measured, so no number depends on it yet).
