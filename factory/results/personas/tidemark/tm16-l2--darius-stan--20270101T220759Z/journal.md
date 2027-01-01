# Journal of Darius Stan

## Block 1, start (~min 0)
Doing: skimmed the problem, looked at the examples in tests. Wrote tm24_fifo_times as t_wm_ms - 10*(n_samples-1-k) from the example 1204,1214,1224,1234.
Expect: host tests pass, then run hits FAULT ID because of the slow start thing.
Feeling: confidence 3/5, frustration 1/5. It's C but this function was easy.
Next: run-twin to see the verdict.

## Block 1, run 1 (~min 33)
Result: pure functions green, reset timing green, but CHIP_ID read at 4503 us got 0xFF because chip is still booting. All other checks not judged. Report says chip was ready at 133000 us.
Doing: retry CHIP_ID in a loop with 1 ms sleeps (up to 200 tries), clear POR_SEEN silently at power-on (source: problem.md R11, datasheet section 10), then continuous mode OS16, enable watermark IRQ bit 1, drain FIFO in one frame in the handler, compute sample times with the FIFO formula, poll STATUS for POR_SEEN every 5 ms and print FAULT POR + restart.
Expect: boot-retry, fifo-config, fifo-drain, fifo-samples green; brownout maybe caught.
Feeling: confidence 3/5, frustration 2/5. Lots of new hardware words, just copied the bits from the header.
Next: run-twin.

## Block 1, run 2 (~min 33)
Result: all green! 23/23, score pass. CHIP_ID at 99002 us, 2988 data lines, brownout caught 1.8 ms after, no overruns, all sample T within 0.8 ms.
Feeling: confidence 5/5, frustration 1/5. Way easier than it looked once the bits were in the header. Host tests + one emulation was enough; didn't need hints.
Next: done, write feedback.
BLOCK DONE