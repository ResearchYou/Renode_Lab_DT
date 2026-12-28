# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter and the headers first, then skimmed problem.md and the datasheet. Level 1 code is obvious: SPI register access via frames, CRC and compensation already done. New stuff: fifo_times is trivial (10 ms spacing), and tm24_run needs continuous mode OS16, watermark IRQ, FIFO drain, slow-start CHIP_ID retry and POR detection/recovery.
Wrote the whole level 2 driver in one go: FIFO times, IRQ handler that reads STATUS, FIFO_LEVEL and drains all samples in one FIFO_DATA frame then prints compensated lines with times from irq_time + (lvl-4)*10, boot retry every 5 ms, and a 5 ms STATUS poll in main for POR. Chose main-thread polling for POR because a brown-out drops INT and the IRQ alone can never report it. Cleared POR_SEEN silently at init since power-on sets it too; print FAULT POR only for the mid-run brown-out.
Expect: host test passes; first emulation maybe fights me on timing/IRQ details. Feeling: confidence 4/5, curious how the Zephyr/emulator timing behaves.
Check: host suite all passed.
Before run 1: emulation should show slow start retries, continuous config, FIFO drains at watermark, one FAULT POR and recovery. Expect maybe some protocol/timing check red on first try. Feeling: confidence 4/5.
Result of run 1: 23/23, 14/14 checks pass first try. Boot retry saw 0x24 at 164 ms; first data line 39.8 ms after boot window (limit 100 ms). 745 watermark IRQs all drained at level 4, worst IRQ-to-frame 32 us; 2980 samples all matched, worst T error 802 us. One brown-out at 19.469 s: FAULT POR 2.4 ms after, first sample 8.2 ms after recovery.
Feeling: confidence 5/5, pretty happy it went green immediately. The polling loop for STATUS every 5 ms is a bit ugly and burns SPI frames, but it's reliable and doesn't disturb the FIFO timing. Zephyr side is mostly hidden by main.c, so I didn't learn much devicetree/west from this, but the IRQ-to-workqueue path and the 500 us tick rounding are visible.
Next: done — passed. Write feedback.

BLOCK DONE