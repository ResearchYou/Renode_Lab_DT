# Predictions before the first run (drv01)

Written after reading `factory/spikes/eth-probe/`, `factory/spikes/csharp-irq-probe/`,
`~/lab-audit/underdeck/trusted/renode/QuadPlant.cs` and `~/lab-wt/gridsync-scn/trusted/model/GridClock.cs`.
No Renode or Zephyr file in the base image had been opened yet; the interface method names below
are guesses from those precedents and are what the first runs test.

- **Q1 (I2C model).** A C# model loaded with `include @ProbeDevice.cs` and attached with
  `LoadPlatformDescriptionFromString "spi_or_i2c: ... @ sysbus.i2c1"` can implement Renode's I2C
  peripheral interface (`II2CPeripheral`, guessed methods `Write(byte address, byte[] data)` and
  `byte[] Read(byte address, int count)`), so no Python fallback is needed. Whether the STM32F4
  I2C controller model calls `Write` and `Read` as two transactions or one combined transaction
  for `i2c_write_read` is the main risk; `i2c_burst_read` (repeated START) gives the same
  sequence. Expect register-pointer reads to work and a per-transaction file log.
- **Q2 (refusals).** (a) No device at address: the controller model may or may not raise NACK
  when no peripheral is attached; guess it does not model ACK/NACK and the Zephyr call either
  succeeds against an empty bus or times out, so -ENXIO/-ETIMEDOUT is an open guess. (b) Model
  refusing a data byte: the interface has no ACK/NACK return value, so not possible with the
  model alone (only by throwing, which aborts the transaction). (c) Clock stretching / holding
  SDA low: the I2C bus is modelled as transaction calls with no line timing, so not
  representable; needs a Renode controller/bus change.
- **Q3 (GPIO IRQ).** Works as in `csharp-irq-probe`: the model raises a `GPIO IRQ` connected to
  an unused NVIC line (62 was unused in the probes), the firmware work item reads status, and
  the model can read `machine.ElapsedVirtualTime` for the latency. Expect latencies of a few
  microseconds to tens of microseconds, constant within a quantum unless the model calls the
  CPU `SyncTime` method by reflection (as `QuadPlant` does). With serial execution and a fixed
  quantum, two runs should have byte-identical model logs (`cmp` equal).
- **Q4 (time inside the device).** A `LimitTimer(machine.ClockSource, ...)` gives virtual-time
  callbacks (busy end at 8.2 ms, FIFO every 10 ms), deterministic because it advances with
  virtual time and serial execution. Expect byte-identical logs across two runs.
- **Q5 (SPI).** The model implements an SPI peripheral interface (guessed `Write(byte)` /
  `Read()` / `FinishTransmission()`). `FinishTransmission` is called when the controller sees
  SPI disabled or chip select released; Zephyr's STM32 SPI driver toggles a GPIO CS, so the
  controller's own idea of a frame may differ from the firmware's. Expect the model to be able
  to see CS edges only if the board GPIO pin is wired into the model (`cs -> gpioa@x`), and
  that `FinishTransmission` alone may not be called per Zephyr frame. A 4-byte frame and two
  2-byte frames should be distinguishable by CS edges in the model log.
- **Q6 (speed and time).** Expect the model not to learn the bus speed (the I2C peripheral
  interface carries no speed argument in the guessed signature). Transactions are instantaneous
  in Renode, so a 16-byte burst read should take about 0 virtual microseconds at both 100 kHz
  and 400 kHz, in both `k_cycle_get_32` and model timestamps.
- **Q7 (cost).** One machine, 30 virtual seconds, one transaction every 10 ms (3000
  transactions): expect roughly 35-70 wall seconds (Renode's own cost was about 1.1 wall s per
  virtual s with a 1 kHz interrupt in `csharp-irq-probe`) and 700-1000 MiB peak.