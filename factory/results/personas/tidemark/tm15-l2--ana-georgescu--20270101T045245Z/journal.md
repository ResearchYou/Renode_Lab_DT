# Journal of Ana Georgescu

## Block 1, before run 1 (~min 4)
Read problem.md and DATASHEET.md fully once. Starter is a clean level-1 polled driver;
level-2 work is FIFO watermark IRQ, sample timestamps, slow-start retry and brown-out
recovery.

Wrote:
- `tm24_fifo_times`: samples complete every 10 ms, so out[k] = t_wm_ms - 10*(n-1-k).
- `fifo_irq_handler`: read FIFO_LEVEL, check STATUS, then one FIFO_DATA frame for all
  present samples (max 96 data bytes), re-arm before printing. Timestamp newest as
  irq_time_ms + 10*(n-4), then use tm24_fifo_times.
- `tm24_run`: soft reset + 3.8 ms wait, poll CHIP_ID every 1 ms until 0x24, read PROM
  in one frame and check CRC (return on FAULT PROM with no later writes), clear the
  power-on POR_SEEN silently, install IRQ, write CONTROL (continuous, OS16) then
  INT_ENABLE bit1, arm. Main loop polls STATUS every 1 ms for POR_SEEN; on brown-out
  print FAULT POR, clear POR_SEEN, reconfigure and re-arm.

Host `check` passed (`tm24 host suite: all checks passed`).
Expect: clean build, reset/identity/prom/protocol/fifo-config/fifo-drain/fifo-overrun/
fifo-samples pass; por-recovery and boot-retry are the risky ones.
Feeling: confidence 4/5, frustration 1/5. Some ambiguity about whether power-on should
print FAULT POR; I clear it silently since the rule says brown-out. Also the handler
checks STATUS for POR before draining to avoid draining an emptied FIFO after a brown-out.
Next: run-twin.

## Block 1, after run 1 (~min 8)
Result: 23/23, all 14 checks green on the first run (seed 1286677694).
Timings: worst IRQ->FIFO_DATA frame start 3 us; worst T error 650 us; brown-out
reported 815 us after BROWNOUT; first data line 36.3 ms after boot window ended.

Mentor notes / realism observations:
- The chip itself is plausible enough (FIFO watermark, W1C flags, POR_SEEN,
  5.8 ms conversion at OS16). The board abstraction hides SPI lock and gives an
  IRQ timestamp and a thread-context handler, which is fair for a teaching twin.
- Realism quirks: brown-out "takes effect at the frame's CS rising edge" and the
  chip ignoring writes during start-up while still accepting the soft-reset frame
  are modellings, not real silicon behaviour. A real driver would not assume a
  frame in flight completes cleanly during a supply dip.
- FIFO_LEVEL then FIFO_DATA is a TOCTOU race on a live part. The intended driver
  reads the level and then asks for exactly that many samples in one frame; a
  real driver would either read a burst sized from the level with a retry/level
  check afterwards or rely on watermark being small enough. I added a STATUS/POR
  guard before draining, but a sample arriving between the two frames leaves one
  record for the next watermark; harmless here because timestamps are computed
  backwards from the next interrupt.
- "Drain soon, print afterwards": re-arming before printing works because lines
  are short, but on real hardware a 6-line UART burst in a work queue can exceed
  the next watermark interval; a production driver would queue samples and let a
  lower-priority printer drain them.
- Boot retry at 1 ms makes 29 frames in the 0xFF window; a real nRF/Zephyr driver
  would use a resettable k_timer or poll at 5-10 ms to save bus traffic. Still
  well inside the 200 ms window and 100 ms first-line budget.
- What students will struggle with: the sample timestamps (newest is t_irq, and
  oldest is 10 ms earlier, not the drain time); re-arming the line; clearing the
  power-on POR flag silently so only the real brown-out prints FAULT POR; and not
  writing STATUS after FAULT PROM.

BLOCK DONE