# Journal of Ioana Popescu

## Block 1, start (~min 0)
Sat down and read problem.md once from top to bottom, then the datasheet sections I need first (6, 7, 8, 10). It is a lot at once; the level 2 part is continuous mode, FIFO, interrupt, brown-out and slow start. I am glad the CRC and compensation already work.

Plan for this block: do the small pure function `tm24_fifo_times` first (it looks like just 10 ms spacing, newest at t_wm_ms), run the host check, then run the twin to see what the first run says. I will not touch the other files because the grader replaces them anyway.

## Block 1, before check (~min 5)
Doing: filled `tm24_fifo_times`: samples are every 10 ms, newest is out[n-1] = t_wm_ms, so out[k] = t_wm_ms - 10*(n_samples-1-k) (source: problem.md section 1 + DATASHEET.md section 7 "10.0 ms period", section 8 example 1204..1234).
Expect: host suite all checks passed.
Result: `check`: tm24 host suite: all checks passed. Good, the pure function was easy after all.
Feeling: confidence 3/5, frustration 1/5. The rest of the task still looks big.

## Block 1, run 1 (~min 8)
Doing: first untouched-ish run of the twin to see what the starter does now (source: problem.md section 1 says it will print FAULT ID and stop because of the slow start).
Expect: host tests pass, then emulation fails identity / FAULT ID because CHIP_ID is read only once while the chip answers 0xFF.
Result: build, host tests, protocol and reset-timing pass (6/23). Identity fails exactly as the statement said: CHIP_ID frame 2 at 4503 us returned 0xff, while the boot window only ended at 103000 us. All the level 2 checks fail because the code never gets past identity, so no PROM read, no continuous mode, no FIFO, no FAULT POR. The brown-out is at about 21.28 s. I noticed the starter returns right after FAULT ID, so the rest of the program never runs.
Feeling: confidence 2/5, frustration 2/5. It is a bit intimidating to see eight red checks, but at least the first two pass and I understand why identity failed.
Next block: read section 10 again about the 0xFF window and add a retry loop for CHIP_ID that sleeps between reads instead of printing FAULT ID immediately. Then the PROM read should actually happen.

BLOCK DONE

## Block 2, before run 2 (~min 22)
Doing: changed the single CHIP_ID read into a retry loop that reads every 5 ms (tm24_sleep_us(5000)) until it sees 0x24, with a 500 ms deadline that prints FAULT ID (source: problem.md section 1 and rule R13, DATASHEET.md section 10 "may answer 0xFF on reads for up to 200 ms"; I chose 500 ms to be safe).
Expect: identity passes, PROM read happens and passes (it will be read after the chip answers), then the old single-shot loop probably still runs but no continuous mode/FIFO checks pass.
Feeling: confidence 2/5, a bit nervous about the deadline value but 500 > 200.
Result: 11/23. Identity, PROM CRC and boot-retry are now green (CHIP_ID 0x24 at 65 ms, first data line 8 ms later). The remaining failures are all the old single-shot polled loop: no CONT_START, no FIFO_READ_FRAME, 300 data lines not matched to FIFO_POPs, no FAULT POR. The UART lines are `T=72 P=99810 C=2319` etc. from the old loop. I see the report keeps saying "no CONT_START line", so next I need to write CONTROL with continuous mode and OS=16, enable the watermark interrupt, and install a handler.
Feeling after run: confidence 3/5, frustration 2/5. The retry fix worked and I actually understand the boot problem now.

Next block: replace the single-shot loop with continuous mode (MODE_CONTINUOUS, OS_16) and INT_ENABLE bit 1, and write the IRQ handler that drains FIFO_DATA and prints samples. I need to think carefully about the timestamps (tm24_irq_time_ms and tm24_fifo_times) and the brown-out handling.

BLOCK DONE

## Block 3, before run 3 (~min 48)
Doing: replaced the single-shot loop with continuous mode: `INT_ENABLE = 0x02` (watermark interrupt, datasheet section 4), then CONTROL = `(OS_16 << 2) | MODE_CONTINUOUS` = 0x12 (section 7, rule R8), and installed `tm24_irq_handler`. In the handler I read FIFO_LEVEL, read exactly 6*n bytes from FIFO_DATA in one frame (one read frame that takes every sample present, section 8 / rule R9), compute times using `tm24_irq_time_ms()` and `tm24_fifo_times`, compensate, re-arm the interrupt, then print the lines afterwards (drain first, print after). `cal` now points to global `g_cal` so the handler can use it.
Expect: CONT_START line appears and fifo-config passes; hopefully fifo-drain, fifo-overrun and fifo-samples pass too. POR will still fail because I have not handled brown-out yet.
Feeling: confidence 3/5, nervous about the timestamp formula `t_irq + 10*(n-4)` when n is not 4, and about the handler being a bit long (38 lines typed this block, costing 30 min).
Result: 20/23! fifo-config, fifo-drain, fifo-overrun and fifo-samples all pass: 369 drains, worst IRQ to frame start 3 us, max FIFO level 4, worst T error 801 us. Only por-recovery fails: no FAULT POR line; the brown-out was at 14950236 us. After a brown-out the chip resets configuration and FIFO and sets POR_SEEN (datasheet section 10), and my main loop only sleeps, so nobody notices.
Feeling after run: confidence 4/5, excited that the FIFO and timing worked first try. Frustration 2/5 because I should have planned the brown-out from the start.

Next block: in the main loop, poll STATUS every few ms; when POR_SEEN is set, clear it with a write of bit4, print exactly one `FAULT POR`, rewrite INT_ENABLE and CONTROL (continuous, OS16) and re-arm the interrupt so samples resume. Also clear the initial power-on POR_SEEN silently before starting, so only the brown-out produces the line.

BLOCK DONE

## Block 4, before run 4 (~min 72)
Doing: after a good PROM, write STATUS = POR_SEEN (0x10) to clear the power-on flag silently. In the main loop, poll STATUS every 2 ms; on POR_SEEN, write 0x10 to clear it, print `FAULT POR\n`, rewrite INT_ENABLE = 0x02 and CONTROL = 0x12, and call tm24_irq_arm() so sampling resumes (source: problem.md R11, DATASHEET.md section 10 brown-out, section 4 STATUS bit4 W1C). I put the initial clear only after the good-PROM check so run B still writes nothing after the bad PROM.
Expect: por-recovery passes, both runs complete, 23/23.
Feeling: confidence 4/5, a bit worried about the SPI frame during the brown-out itself, but datasheet says the brown-out takes effect at CS rising and the next poll should see it within 2 ms.
Result: 23/23, passed! FAULT POR was printed 1770 us after the brown-out (limit 50 ms), first FIFO_PUSH 7569 us after (limit 100 ms), STATUS_CLEAR por=1 was seen, two CONT_STARTs, 2980 data lines, worst T error 802 us, max FIFO level 4. Both run A and run B pass all checks.
Feeling: confidence 5/5, very relieved and happy. The part I was most unsure about was the handler timestamps and the brown-out polling, but reading the datasheet section by section and printing after draining made it work. I learned how a level interrupt and FIFO watermark fit together and why clearing a flag with W1C matters. I did not need any hints.

BLOCK DONE