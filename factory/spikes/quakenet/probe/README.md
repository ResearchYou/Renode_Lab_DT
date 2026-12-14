# Known-good LIS2DW12 baseline (Renode 1.16.1, Zephyr 4.4.1, stm32f4_disco)

Run on the cluster (qn-lis-probe11):

    ./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware factory/spikes/quakenet/probe \
      --firmware-path /work --cpu 2 --mem 3Gi --timeout 900 --id <id> --cmd 'bash /work/probe.sh'

It builds Zephyr's `samples/sensor/accel_trig` with `lis.overlay` (LIS2DW12 at I2C1 0x19, PB6/PB9,
INT1 on PB0, ODR 100 Hz) and `extra.conf`, and runs 2.3 virtual s with `FeedAccelerationSample`.

Result: 100 samples per virtual s; 0.5 g, -0.25 g, 1 g read as 4.900500, -2.450250, 9.801001 m/s^2
(1 g = 9.801001: +-2 g, 14-bit); about 20 s wall for 2.3 virtual s with one station.

Three Renode 1.16.1 problems and the workarounds used here:

1. `CONFIG_I2C_STM32_INTERRUPT=y` (the default): STM32F4_I2C's event interrupt never clears; the
   CPU loops in `i2c_stm32_event` (1.8 M register accesses in 0.15 virtual s, run qn-lis-probe2).
   `extra.conf` sets `CONFIG_I2C_STM32_INTERRUPT=n` (polled transfers).
2. STM32F4_I2C never calls `FinishTransmission` on STOP, so the stock LIS2DW12 takes every later
   message's register byte as data (all configuration writes land in WHO_AM_I, qn-lis-probe4/5).
   `LIS2DW12Bus.cs` restarts the address phase before each write message.
3. The stock model holds INT1 high while data-ready is routed, so the edge-triggered EXTI fires
   once; and STM32F4_I2C fetches one byte per read message, answering the rest with zeros
   ("Tried to read from an empty fifo"). The wrapper pulses INT1 at `DrdyHz` (default 100) and
   returns the whole 6-byte X/Y/Z block (2 bytes at the temperature register).

Use `machine LoadPlatformDescriptionFromString "acc: Sensors.LIS2DW12Bus @ i2c1 0x19 { Interrupt1 -> gpioPortB@0 }"`
after `include @.../LIS2DW12Bus.cs`. The wrapper forwards `FeedAccelerationSample(x, y, z, repeat)`
and `AccelerationX/Y/Z`; add other forwards (for example `FeedAccelerationSamplesFromRESD`) the
same way.

## RESD (review probe, runs cz-qn-resd1 and cz-qn-resd2)

- The RESD layout in the plan (header, block 0x02/0x0002, subheader start/period, metadata
  size, i32 x/y/z in micro-g) is byte-identical to the image's `csv2resd.py` output for the
  same 1000 samples (cz-qn-resd1). `construct` is now in the base image, so `csv2resd.py` runs.
- The stock `FeedAccelerationSamplesFromRESD` does **not** work through the wrapper: the inner
  `LIS2DW12` is not registered in the machine, so every form fails with
  `ArgumentException: Couldn't find machine for a given peripheral of type ...LIS2DW12`
  (before the first `RunFor` it kills Renode; after boot the script stops at that line).
- `LIS2DW12Bus.PlayResd @/abs/file.resd` replaces it: the wrapper reads the first
  constant-frequency acceleration block and, on every `DrdyHz` tick, sets the acceleration to
  the sample whose time is the latest one at or before the tick (block `start_time` is absolute
  virtual time in ns). It holds the last sample after the file ends. Properties `ResdSamples`,
  `ResdApplied`, `ResdLastIndex`, `TickNs`. Call it before or after the first `RunFor`.
- With PlayResd, cz-qn-resd2 read one new sample per printed line at 100 Hz (line n = k n-1).
- **Quantisation:** the Zephyr driver runs the sensor in low-power mode 1 (12-bit). Values
  truncate toward zero to 0.9765625 mg steps (4 LSB of the 14-bit scale): 1 mg reads 0.009571
  m/s^2, 27 mg reads 0.258424 (26.37 mg), 6.279 mg reads 0.057427, -6.279 mg reads -0.057427.
  Printed m/s^2 = LSB14 x 9.801001 / 4096 with LSB14 = 4 x trunc(mg / 0.9765625).
  `power-mode = <4>;` in the overlay should select high-performance 14-bit mode (not tried).
- `probe/resd/run.sh` (with `mk.py`) reproduces both runs.
