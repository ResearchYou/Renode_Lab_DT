# Journal of Andrei Ionescu

## Block 1, start (min 0)
Skimmed `src/main.c` and `src/tm24.c` first, then `problem/problem.md` and the datasheet. The starter is basically the level 1 single-shot thing; I need to fill `tm24_fifo_times` (trivial: samples are 10 ms apart, newest at `t_wm_ms`) and rewrite `tm24_run` for continuous 100 Hz, OS16, FIFO watermark IRQ, the slow-start ID retry, and POR recovery. Will not bother with extra abstraction layers here; one drain path, a small queue between IRQ and UART printing so the handler is not stuck in printk. Writing the whole thing before the first run. Confidence 4/5.

## Block 1, run 1 (~min 28)
Did: wrote `tm24_fifo_times` (10 ms spacing, newest at t_wm_ms); rewrote `tm24_run` with ID polling every 1 ms, continuous OS16, watermark IRQ draining FIFO in one frame, queue for UART printing, and main-loop STATUS polling for POR (clear + reconfigure).
Check: host suite passed on first try.
Expect: ID and PROM pass, FIFO drain starts fast, data lines T spaced by 10 ms, brown-out prints one `FAULT POR` and recovers.
Feeling: confident 4/5, slightly suspicious about my `newest` time calculation when FIFO_LEVEL > 4 and about print timing.

## Block 1, run 1 result (~min 30)
Result: 23/23 points, all 14 checks green on the first run. Worst T error 801 us, worst IRQ-to-drain 27 us, no overrun, brown-out reported in 1.28 ms and sampling resumed 7.1 ms after. Serial 2976 data lines, 744 watermark drains. Honestly the Zephyr/Renode toolchain is not the monster I expected, though I still think the blocking `printk` in a workqueue would be ugly in a real product; the queue saved it. Seed 1289343799. Done and first, probably. Time to go home.
Feeling: confidence 5/5, satisfaction 5/5.
BLOCK DONE

