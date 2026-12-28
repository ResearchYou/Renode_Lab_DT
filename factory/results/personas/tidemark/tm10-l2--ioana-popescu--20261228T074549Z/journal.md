# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the problem and the datasheet once. The level 1 starter is already there; the new pure function is tm24_fifo_times. Datasheet section 8 says the newest sample completes at t_wm_ms and each older one is 10 ms before it (continuous mode is 100 Hz, period 10.0 ms). So out[k] = t_wm_ms - 10 * (n_samples - 1 - k). Wrote that. Feels simple enough after the worked example 1204,1214,1224,1234. Confidence 3/5.
Result: check passed, `tm24 host suite: all checks passed`.
Then looked at starter's single CHIP_ID read; datasheet section 10 says the chip may answer 0xFF for up to 200 ms while loading PROM. Changed it to ask CHIP_ID in a loop, sleeping 1 ms between attempts, up to 500 tries, then FAULT ID.
Next: run the twin to see if boot/identity gets past the 0xFF. Expect maybe FIFO/other checks red but data lines should appear.
Result: run-01. identity and boot-retry went green: CHIP_ID 0x24 at 168002 us, first data line 8 ms later (limit 100 ms). PROM/protocol/reset still green. Still red: fifo-config, fifo-drain, fifo-samples, por-recovery (still using the old single-shot loop).
Started the continuous setup in tm24_run: clear POR_SEEN, write INT_ENABLE watermark bit, arm the interrupt, write CONTROL continuous OS=16. Declared g_cal and fifo_irq but handler and main loop not written yet (mid-task).
Feeling: confidence 3/5, a little tired, the flags are a lot. Next block: write fifo_irq to drain the FIFO fast and print samples with tm24_fifo_times, then replace the old loop with the STATUS polling loop for POR.
BLOCK DONE

## Block 2, start (~min 20)
Wrote fifo_irq: read FIFO_LEVEL, one FIFO_DATA frame for level*6 bytes, arm the interrupt, then print afterwards. Used tm24_fifo_times with newest = irq_time + 10*(level-4) (source: datasheet section 8: the interrupt rises when the 4th sample is appended, extra samples are 10 ms apart). Replaced the old single-shot loop with a 5 ms sleep loop reading STATUS and, on POR_SEEN, printing FAULT POR, clearing bit 4, and writing INT_ENABLE and CONTROL again (source: datasheet section 10).
Expect: fifo-config/drain/samples and por-recovery go green.
Result: run-02 all green, 23/23 points. FIFO drained in one frame per IRQ (worst start 18 us after IRQ), 2988 samples exact except T worst error 302 us, FAULT POR 968 us after brown-out, samples resumed 6.8 ms after. Boot retry still green.
Feeling: confidence 5/5, relieved and a bit surprised it went through in one run. The FIFO and interrupt was less scary than the datasheet made it sound.
Next: done; write feedback.
BLOCK DONE

