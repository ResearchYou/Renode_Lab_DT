# Journal of Ana Georgescu

## Block 1, before run 1 (~min 8)
Read problem.md and DATASHEET.md once, completely. Finished the level-1 pieces are fine.
Changed firmware/src/tm24.c:
- Implemented tm24_fifo_times with newest at t_wm_ms, older samples 10 ms apart (source: DATASHEET section 8, general rule and example).
- Replaced the single-shot loop with: soft reset, 3.8 ms quiet, CHIP_ID retry every 1 ms up to 1 s with FAULT ID on timeout (source: problem.md R13, DATASHEET section 10), one-frame PROM read + CRC, silent clear of POR_SEEN, install IRQ handler, INT_ENABLE watermark (bit 1), CONTROL continuous 100 Hz OSR16 (code 4, value 0x12) (source: DATASHEET sections 4, 7, 8).
- IRQ handler reads one 25-byte FIFO_DATA frame (4 samples), computes times from tm24_irq_time_ms, compensates, prints T/P/C oldest first, then re-arms the IRQ. Drain starts immediately in the workqueue handler, well under the 5 ms limit, so exactly 4 samples are present (no FIFO_LEVEL race).
- Main loop sleeps 2 ms and polls STATUS for POR_SEEN; on brown-out clears the bit, prints FAULT POR once, re-arms and restarts continuous mode (source: problem.md R11, DATASHEET section 10).

Realism notes for mentors: on real silicon I would not poll STATUS every 2 ms from the main thread; I would hang brown-out detection off a supply monitor or the sensor's INT line, and reconfiguration after a brown-out would be a proper state-machine reset of the driver (and probably a re-read of PROM on parts where PROM could be disturbed; here the datasheet guarantees PROM survives). The helper's IRQ handler running in a workqueue thread rather than hard ISR is fair for Zephyr, though the 5 ms drain deadline then depends on workqueue latency.

check: host suite passed (tm24 host suite: all checks passed), 64 typed lines this block.
Expect: build/host pass; start-up retry and FIFO drain green; maybe por-recovery/identity timing surprises from the first twin run.
Feeling: confidence 4/5, curiosity about what the twin logs look like.
Next: run the twin and read the report/log if anything is red.

## Block 1, after run 1 (~min 13)
Run 1: TM_SEED=648162408, 14/14 checks, 23/23 points, pass on the first run.
Report highlights: CHIP_ID 0x24 at 160502 us after 105 ignored frames; first data line 36.3 ms later; 745 IRQ 1 edges all at FIFO level 4; worst IRQ->FIFO_DATA frame start 8 us; 2980 sample lines all exact P/C and T error <= 302 us; brown-out at 13.09 s reported in 994 us with STATUS_CLEAR por=1 and sampling back 6.8 ms after the check's reference point; 0 overruns, 0 protocol errors.
Feeling: confidence 5/5. It just works, which is nice but also a bit suspiciously clean for an emulator.
Mentor notes / realism: the twin's workqueue delivers the IRQ handler in ~8 us every time; on a real STM32/Zephyr build with printk in the same workqueue I would expect jitter that could occasionally blow the 5 ms drain deadline, so a production driver would drain from a high-priority thread or a timer and only print from a lower-priority logger. Polling STATUS every 2 ms from the main loop is also not what I'd ship; a supply-monitor interrupt or the INT line's falling edge would be cleaner. Otherwise the datasheet behaviour (FIFO period, watermark, latch, POR, quiet time) is coherent and matches real parts closely enough for teaching.
What students will struggle with: (1) reconstructing sample times, especially that the newest sample is the watermark instant and older ones step back 10 ms; (2) clearing POR_SEEN silently at power-on without printing FAULT POR; (3) retrying CHIP_ID through the 0xFF window instead of the starter's one-shot FAULT ID; (4) printing no data and writing no config after a bad PROM; (5) clearing the POR flag and reconfiguring within the 50/100 ms windows. The starter's completed CRC/compensation code is a fair starting point.
Time used: one 20-minute block (64 typed lines), one twin run, zero hints.

BLOCK DONE