# Predictions before the first run (sk03, TimeCage probe)

Written after reading `factory/spikes/driver-probe/` (README, `ProbeDevices.cs`, `q5.resc`,
`fw/src/main.c`, `docs/prediction.md`), `CANDIDATES-S3.md` C5 and section 5, and the last
ten lessons of `results/LEDGER.md`. The image is `renode-lab/base:zephyr4.4.1-renode1.16.1`
on `stm32f4_disco`, serial execution, one machine.

The pin model logs every `OnGPIO` edge of `gpioPortB` pins 0..3 with virtual microseconds
after calling the CPU `SyncTime` by reflection, as `undaverde/trusted/renode/SignalHead.cs`
and `QuadPlant.cs` do: inside a quantum the machine clock stands still until `SyncTime`
advances it to the executed cycles.

- **Q1 (fixed work, fixed width?).** Expect the width of a loop pulse to be non-zero and
  roughly proportional to the iteration count, with all 100 widths of one length equal
  (distinct values 1) because virtual time is deterministic under serial execution. It
  should NOT be a whole multiple of the 100 us quantum, because `SyncTime` exposes the
  sub-quantum executed cycles (QuadPlant's comment: without it every latency below 100 us
  reads 2 us). The 10 us and 1 ms quanta should change the width little (executed cycles
  are the same), but the 1 ms quantum may add up to one quantum of scheduling slack on
  wake-ups. Risk from CANDIDATES C5: `drv01` saw 0..13 us CS pulses and 101 us IRQ
  latency, so if `SyncTime` does not advance with a tight loop the widths could be 0 or
  whole quanta; that is the measurement.
- **Q2 (same twice?).** Expect the two pin logs of the same run in one pod, and the log of
  the second pod, to be byte-identical (`cmp` equal): deterministic virtual clock, serial
  execution, and driver-probe's `drv01-q3c`/`drv01-q4` model logs were byte-identical.
- **Q3 (release grid).** Threads sleep with `k_sleep(K_TIMEOUT_ABS_TICKS(next))` on a 2 kHz
  tick (500 us), all periods multiples of the tick, same epoch tick. Expect start edges on
  the ideal grid with a constant small offset (tick ISR + scheduling latency, likely one
  quantum or a few us), so min ~ median ~ max for each job (or quantised to the 100 us
  quantum), and counts 1000, 500, 200, 100 in 10 virtual s. The risk is that thread wake
  adds a whole tick (500 us) or quantum (100 us) of jitter; then the distance is bounded
  by that and is not zero.
- **Q4 (preemption in the log).** With fixed priorities 10 > 20 > 50 > 100 ms, the long
  (4x) pulse of the 50 ms job at one release should have the 10 ms and 20 ms pulses nested
  inside it, each on its own grid, and the 100 ms job should be late by the remaining
  overrun (about 4x nominal work, ~20 ms if the calibration hits ~5 ms nominal). With all
  four at one priority there is no preemption: the 50 ms long pulse is not interrupted,
  the 10/20 ms starts appear after it (late), and the 100 ms job is late by the whole
  overrun plus their work. The logs differ in the lines between the 50 ms job's start and
  end edges: nested 10/20 pulses versus none.
- **Q5 (cost).** Expect about 0.5-1.5 wall s per virtual s for one machine (driver-probe
  `drv01-q7b`: 39 wall s Renode for 30 v s with 3000 I2C transactions), so 10 v s is
  ~10-20 wall s Renode, plus ~25 s build; peak pod memory (metrics.json includes build)
  under 1000 MiB, Renode alone ~400-600 MiB. The pin log of Q3 10 v s should have
  2*(1000+500+200+100) = 3600 lines and about 25 bytes a line (~90 KB); 30 v s about
  10800 lines (~270 KB).