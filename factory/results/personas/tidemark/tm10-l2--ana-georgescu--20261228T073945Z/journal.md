# Journal of Ana Georgescu

## Block 1, start (min 0)
Read problem, datasheet, starter. Level 2 needs: fifo_times (10 ms spacing, newest at t_wm), boot retry on CHIP_ID 0xFF, continuous OS16 at 100 Hz with watermark IRQ 1, drain whole FIFO in one FIFO_DATA frame before printing, POR brown-out detection + clear + reconfigure within 50/100 ms.

Realism notes so far:
- Datasheet says soft reset quiet 2.8 ms; starter sleeps 3.8 ms "on the 500 us tick" - k_sleep rounding would give 3.0 ms, 3.8 ms is conservative but comment is slightly off.
- A level-triggered INT with workqueue deferral is realistic, but a real nRF/STM32 design would drain in the ISR or via DMA; here SPI in workqueue thread hides the latency. Acceptable for a lab.
- Polling STATUS every 4 ms from a thread for POR_SEEN is a plausible but wasteful design; the chip has no POR interrupt line in the datasheet, so polling is the only option. I'd flag that in a real product.

Doing: implemented tm24_fifo_times, watermark drain handler (level read then one FIFO_DATA frame of 6*level bytes, times from IRQ time shifted by 10 ms per extra sample), boot CHIP_ID retry every 1 ms up to 1 s, PROM check unchanged, clear POR_SEEN, configure INT_ENABLE=0x02 then CONTROL=0x12, poll STATUS every 4 ms for POR_SEEN and reconfigure on brown-out.
Expect: host suite passes; first twin run shows boot retry, FIFO timing, brown-out recovery; maybe T rounding issues or drain-timing issues.
Result: check passed 40/40. First twin run passed 23/23, all 14 checks. T error max 699 us (well within 1.5 ms), drain worst 18 us, brown-out caught 1026 us after event, boot retried 83 times in 0xFF window, first sample 36 ms after boot. Run A 12.9 s wall, 14 s CPU.
Feeling: confidence 5/5, satisfaction 4/5. Clean first-shot pass.
Realism / mentor notes:
- The "slow start" is 127 ms of 0xFF on CHIP_ID; a real sensor usually has a DRDY/status pin rather than polling a register every 1 ms for 127 frames. The 83 frames of CHIP_ID polling is noisy on a shared SPI bus; with a real part I'd check a power-good/INT line or back off.
- Polling STATUS every 4 ms for POR_SEEN works but generates ~7500 extra SPI frames in 30 s; real brown-out detection would use a supply supervisor or reset flag latched by the MCU. The datasheet has no POR interrupt so polling is forced by the exercise.
- Workqueue deferral means INT->drain is 18 us here; on real Zephyr a thread wake could be 100+ us and if printing (blocking UART) synchronously in the handler, 4 lines at 115200 baud take ~9 ms, still under the 40 ms watermark window, but a student who prints before draining would overrun the FIFO.
- Time T is the IRQ time (ms), not the FIFO read time; the 10 ms backward formula is key. Students will likely use uptime at read or print time and fail fifo-samples.
- Brown-out clears configuration silently; a student who only polls STATUS for errors or only re-enables INT_ENABLE without CONTROL will look healthy but produce no samples.
Next: session complete with pass; write feedback.

BLOCK DONE