# Journal of Andrei Ionescu

## Block 1, pre-run (~min 0-15)
Read the starter code and then skimmed problem.md and DATASHEET.md. Level 1 polled driver is clear. Wrote tm24_fifo_times (10 ms spacing back from newest) and replaced the polling loop with continuous mode OS16, watermark IRQ handler draining FIFO_DATA with a level read, boot ID retry loop, power-on POR clear, and main-thread STATUS polling for brown-out printing FAULT POR and reconfiguring. Also made the handler time formula use irq_time + 10*(n-4).
Expect: check compiles and host suite green; run-twin passes ID/PROM/fifo-config/fifo-samples, maybe STM32/Zephyr quirks in handler or timing.
Feeling: confidence 4/5, frustration 1/5. This is just register work; Zephyr/Kconfig is the only unknown but starter already gives all helpers.
Result: check compiled clean, host suite all checks passed.
Feeling: confidence 4/5, frustration 1/5. Good.
Next: run-twin to see the emulation and report.

## Block 1, pre-run 1
Doing: run-twin on the new driver (continuous OS16, watermark IRQ drain, ID retry, POR clear/recovery).
Expect: identity, prom-crc, fifo-config, fifo-drain, fifo-samples pass; maybe timing/POR edge cases.
Result: all 23/23 points, 14/14 checks green on the first run (seed 32246710). Boot window 62 retries, first data line 36.8 ms after ID answered, brown-out FAULT POR in 0.5 ms, 2988 samples with worst T error 0.8 ms, zero overruns.
Feeling: confidence 5/5, frustration 1/5. First try, 23/23. The datasheet + starter helpers made this straightforward; the only odd thing was the 500 us tick forcing a 3.8 ms sleep for a 2.8 ms quiet time, and the interrupt handler running in a workqueue thread instead of an ISR.
Next: nothing, done. Would show this to the team lead.

BLOCK DONE

