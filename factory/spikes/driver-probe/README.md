# Driver probe (drv01): writing a driver against a device model in Renode 1.16.1 and Zephyr 4.4.1 on `stm32f4_disco`

Feasibility spike for "write a driver from a datasheet": the trusted side is a C# peripheral model
loaded at run time (`include @ProbeDevices.cs`), the participant firmware is one Zephyr application
selected with `-DAPP_TEST=1..7`. Prediction committed before the first run:
`docs/prediction.md` (commit `5dd233db4ce9a13cc8e94825a8ef4a3b39d2578b`, 2026-12-26 13:14:53 +0200);
first run `drv01-inspect` started 2026-12-26 13:15:22.

Interfaces read in the image by a C# reflection model (`drv01-inspect`, `output/output/dump_renode.log`):
`Antmicro.Renode.Peripherals.I2C.II2CPeripheral { void Write(byte[] data); byte[] Read(int count); void FinishTransmission(); }`
and `Antmicro.Renode.Peripherals.SPI.ISPIPeripheral { byte Transmit(byte data); void FinishTransmission(); }`.
`STM32F4_I2C` (I2C1 `0x40005400`, IRQs 31/32) is a `SimpleContainer<II2CPeripheral>` and picks the
slave by the address byte in `SimpleContainerBase<T>.TryGetByAddress`; the device callback gets no
address. No Renode `.cs` sources are in the image; method names came from that reflection dump.

| Q | Answer | Evidence (run, file, quoted line) |
|---|---|---|
| Q1 | Yes: a C# model compiled at run time works, attached at `i2c1 0x38`, with a 16-byte map and pointer; `i2c_write_read` and `i2c_burst_read` return 0 and the model's values after a write (`A5 15 16 17`). One caveat: `STM32F4_I2C` calls `Read(1)` once per read message and queues whatever array comes back, so the model returns the 16-byte map from the pointer; `FinishTransmission` is never called. | `drv01-q1e`, `output/output/uart_q1.log`: `Q1 write_read ptr=04 ret=0 r=14 15 16 17`; `Q1 write_read_after ret=0 r=a5 15 16 17`; `output/output/model_q1.log`: `201 START W 04 STOP` and `201 START R 14 15 16 17 18 19 1A 1B 1C 1D 1E 1F 00 00 21 00 STOP`. |
| Q2 | (a) Absent address: `i2c_write_read`/`i2c_write` return `-5` (`-EIO`); possible as it is, decided by `SimpleContainerBase<II2CPeripheral>.TryGetByAddress`/`STM32F4_I2C.selectedSlave` raising `acknowledgeFailed`. (b) Model refuses a data byte: `II2CPeripheral.Write(byte[])` returns `void`, so throwing kills Renode (`rc=1`, firmware never gets a return value); not possible with the model alone, needs a controller/bus change to return NACK. (c) Hold the bus / clock stretching: not representable, the bus is transactions (`Write`/`Read`/`FinishTransmission` have no clock or SDA line); `HoldBus` only logs and the call returns 0 in the same `12425` cycles (`73` us) as normal. | `drv01-q2`, `output/output/uart_q2_normal.log`: `Q2 absent_addr_3c write_read ret=-5`; `output/output/uart_q2_nodev.log`: `Q2 present_write ret=-5`; `output/output/uart_q2_hold.log`: `Q2 hold_write ret=0 cycles=12425 us=73`; `output/output/renode_q2_refuse.log`: `FATAL UNHANDLED EXCEPTION: System.InvalidOperationException: driver-probe refuses data byte` (`RENODE q2_refuse rc=1`). |
| Q3 | Works with a level IRQ on NVIC line 62, masked in the ISR and cleared by the work item's status read: all twenty raised-to-status-read latencies were `101` us (raw virtual time `100` us, `SyncTime` adds `1` us); the two model logs are byte-identical. (Each line assertion gave two work reads, the second saw status `0x00`, so `work_count=40`; latency is logged only on the data-ready read.) | `drv01-q3c`, `output/output/model_q3_a.log`: `10300 EVENT_READ raw_us=10300 synced_us=10301 raised_at=10200 latency_us=101` (same for events 1..20); `cmp /workspace/output/model_q3_a.log /workspace/output/model_q3_b.log` -> `CMP q3 a b: identical`. |
| Q4 | A `LimitTimer(machine.ClockSource, 1000000, ...)` one-shot (limit 8200) gives the 8.2 ms busy end and a periodic 10000 limit gives the 10 ms FIFO; reads before the end show busy=1 and the old sample `21`, after it new sample `41`; 8 pushes then overrun. Two runs' model logs are byte-identical. | `drv01-q4`, `output/output/uart_q4_a.log`: `Q4 t0 status=01 sample=21`, `Q4 t4ms status=01 sample=21`, `Q4 t10ms status=02 sample=41`, `Q4 fifo_after_95ms status=84 count=8 overrun=1`; `output/output/model_q4_a.log`: `200 BUSY_START`, `8400 BUSY_DONE sample=41`, `101301 FIFO_OVERRUN count=8`; `cmp /workspace/output/model_q4_a.log /workspace/output/model_q4_b.log` -> `CMP q4 a b: identical`. |
| Q5 | `ISPIPeripheral.FinishTransmission()` is the method for chip-select release, but with Zephyr's STM32 SPI driver it is NOT called (no `FINISH` line). The model can still see frame ends by wiring the board's GPIO CS pin to a model GPIO receiver (`gpioPortA: { 4 -> spi_probe@0 }`, `IGPIOReceiver.OnGPIO`); `CS -> gpioPortA@4` alone did not deliver CS edges (`drv01-q5d`). One 4-byte frame and two 2-byte frames are distinct in the CS log. | `drv01-q5e`, `output/output/uart_q5.log`: `Q5 one_frame ret=0 rx=00 a1 a2 a3`; `Q5 split_frame1 ret=0 rx=00 a1`; `output/output/model_q5.log`: `100 CS_EDGE 0`, `100 FRAME_START n=2`, 4 `BYTE` lines, `100 CS_EDGE 1`, `100 FRAME_END n=2 bytes=4 dur_us=0`, then `5503 FRAME_END n=3 bytes=2` and `11003 FRAME_END n=4 bytes=2`. |
| Q6 | The model does not learn the bus speed: `II2CPeripheral` carries no speed and the log is identical in form at 100 kHz and 400 kHz. A 16-byte burst read takes 0 model virtual microseconds at both speeds (same timestamp on START W and START R), while `k_cycle_get_32` around the call reads `16926` cycles (`100` us) at 100 kHz and `16640` (`99` us) at 400 kHz, about one 100 us quantum, not bus time. | `drv01-q6`, `output/output/uart_q6.log`: `Q6 standard_100k cfg=0 ret=0 cycles=16926 us=100 b0=14 b15=00`; `Q6 fast_400k cfg=0 ret=0 cycles=16640 us=99 b0=14 b15=00`; `output/output/model_q6.log`: `200 START W 04 STOP` / `200 START R ...` and `5601 START W 04 STOP` / `5601 START R ...`. |
| Q7 | One machine for 30 virtual seconds, 3000 transactions every 10 ms: Renode process `39.03` wall s and `876624` kB max RSS (856 MiB); the lab pod last line is `wall_seconds 73.46`, `memory_peak_bytes 1021419520` (974 MiB, includes the firmware build), `cmd_seconds 67.885`. | `drv01-q7b`, `output/output/time_q7.txt`: `Elapsed (wall clock) time (h:mm:ss or m:ss): 0:39.03`, `Maximum resident set size (kbytes): 876624`; `output/output/uart_q7.log`: `Q7 i=2999 ret=0 v=14 t=29990`, `Q7 done bad=0`; `log.txt`: `@@LAB_METRICS@@ {"exit_code": 0, "cmd_seconds": 67.885, ..., "memory_peak_bytes": 1021419520, ...}`. |

Differences from `docs/prediction.md`: Q1 interface methods are `Write(byte[])`, `Read(int)`,
`FinishTransmission()` with no address argument, and `Read(1)` must return the whole block (not
`Write(address, data)`/`Read(address, count)`); Q2(b) model-only refusal is not even a clean error
return: an exception aborts Renode; Q3 latency is exactly one 100 us quantum plus 1 us (`SyncTime`);
Q5 needs the `gpioPortA: { 4 -> spi_probe@0 }` GPIO-port map rather than `cs -> gpioa@x`, and
`FinishTransmission` is not called; Q6 firmware `k_cycle_get_32` reports ~100 us (one quantum), not
zero, though model timestamps are 0 us; Q7 peak includes the build in metrics.json (974 MiB) and
Renode alone is 856 MiB.

## What a scenario could grade from the device's log

- The register pointer and data bytes each I2C write sends, and the order/contents the read returns
  (`q1e` log: `START W 04 A5 STOP`, `START R A5 15 16 17 ...`).
- Whether the driver waited for the 8.2 ms busy end before taking a new sample (`q4`: `200 BUSY_START`,
  `8400 BUSY_DONE sample=41`; `Q4 t4ms status=01 sample=21`, `t10ms status=02 sample=41`).
- Whether the driver reads the FIFO in time, and the exact 10 ms push cadence and overrun point
  (`q4`: `91301 FIFO_PUSH count=8`, `101301 FIFO_OVERRUN count=8`).
- The virtual-time delay from a data-ready raise to the work item's status read, and the twenty
  event sequence (`q3c`: `raised_at=10200 ... latency_us=101`; identical across runs).
- The transaction cadence over 30 s and SPI frame boundaries: 3000 10 ms transactions (`q7b`:
  `t=29990`, 6000 log lines) and a 4-byte frame versus two 2-byte frames (`q5e`: `bytes=4` versus
  `bytes=2`, `bytes=2`).

## What it could not

- The I2C address as seen by the device: the controller selects the slave before the call and
  `II2CPeripheral.Write`/`Read` have no address argument (`q1e`, `q2`).
- Bus speed or bus-time cost: 100 vs 400 kHz give the same 0-us transaction log (`q6`).
- A per-byte NACK or refusal: throwing in `Write` aborts Renode (`q2_refuse`); the only error the
  firmware saw was `-5` from an absent address (`q2_normal`, `q2_nodev`).
- Clock stretching or SDA held low: `HoldBus` only changed a log line, the call returned `0` in
  `73` us as normal (`q2_hold` vs `q2_normal`).
- Stop/hardware acknowledge edges or how many bytes the firmware actually consumed from a read: no
  `FinishTransmission` call in I2C or SPI logs (`q1e`, `q5e`), and the model logs the whole 16-byte
  return block once per read message; SPI frame ends were visible only because the GPIO CS was
  wired to `IGPIOReceiver.OnGPIO`.

## Reproduce

From `factory/spikes/driver-probe` (each script builds `fw/` for that test with `-DAPP_TEST=N` and
runs Renode with `/work/p/qN*.resc`; `--collect /workspace/output` returns logs under
`output/output/`):

```bash
export PATH=$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
export TMPDIR=$HOME/lab-scratch/drv01/tmp
for q in q1 q2 q3 q4 q5 q6 q7; do
  lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 \
    --firmware . --firmware-path /work/p --cpu 1 --mem 2Gi --timeout 600 \
    --collect /workspace/output --id drv01-$q --out ~/lab-runs/drv01/$q \
    --cmd "bash /work/p/$q.sh"
done
```

The same command with `--cmd 'bash /work/p/inspect.sh'` (and `inspect2.sh`..`inspect11.sh`) repeats
the source/interface inspections; `Dump*.cs` are their reflection models. `q5.sh` adds
`-DEXTRA_DTC_OVERLAY_FILE=/work/p/spi1.overlay`. Run `q3.sh`/`q4.sh` write both model logs and print
the two `cmp` results; `q7.sh` prints `/usr/bin/time -v` and the lab metrics line.