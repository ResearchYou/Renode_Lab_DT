# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md for the examples. New function `tm24_fifo_times`: samples are every 10 ms, and t_wm_ms is the newest one. So for n samples oldest first, out[k] = t_wm_ms - 10*(n-1-k).
Did: wrote the loop in tm24_fifo_times (source: problem.md section 1 + datasheet section 8 example).
Expect: host suite green.

## Block 1, check (~min 2)
Result: `check` says tm24 host suite all checks passed. 1 typed line counted.
Feeling: confidence 3/5, frustration 1/5. Okay, that part was easy.

## Block 1, run 1 (~min 4)
Did: ran twin. Did not change anything else.
Expect: maybe it gets past build/host now, then something red.
Result: 6/23. Build, host tests, reset timing, protocol pass. It says FAULT ID: CHIP_ID frame 2 read 0xFF and nobody asked again. Everything about continuous mode is also red (no CONT_START).
Feeling: confidence 2/5, frustration 2/5. The report text is long, I looked at the FAIL lines mostly.

## Block 1, run 2 (~min 10)
Did: changed CHIP_ID to retry in a loop with 1 ms sleep, up to 1000 tries (source: report said chip answers 0xFF for a while, and problem.md says slow start).
Expect: identity green, boot-retry green.
Result: 11/23. identity, prom-crc and boot-retry went green! Data lines now print T=79... because it still runs the old single-shot loop. Continuous/FIFO stuff all still red. Brown-out at 15.2 s still no FAULT POR.
Feeling: confidence 3/5, frustration 2/5. Still 4 runs shot already? No, 2. The remaining part looks like the "hardware" part.
Next: continuous mode, watermark interrupt, FIFO drain. Need to read section 8 again for exact bits.

## Block 2, run 3 (~min 34)
Did: read datasheet section 8 again. Replaced the old single-shot loop with an interrupt handler that reads FIFO_LEVEL, drains that many samples in one FIFO_DATA frame (max 96 bytes), re-arms the IRQ, then prints them. Time for newest sample is tm24_irq_time_ms() + 10*(n-4), then tm24_fifo_times. Configured STATUS clear bit4, INT_ENABLE bit1, CONTROL 0x12 (continuous + OS16), installed handler.
Expect: continuous/FIFO checks maybe green, brown-out still not handled.
Result: 20/23! All FIFO stuff green, worst T error 802 us, no overruns. Only por-recovery red: no FAULT POR line when BROWNOUT at 11690683 us.
Feeling: confidence 4/5, frustration 1/5. The handler worked first try, kind of cool. Typing 34 lines this block cost 34 minutes.
Next: need to poll STATUS for POR_SEEN, print FAULT POR once, clear bit4, and restart continuous mode. Section 10 says brown-out resets config/FIFO/INT.

## Block 3, run 4 (~min 58)
Did: in the main sleep loop, read STATUS every 5 ms. If POR_SEEN is set, print "FAULT POR", write STATUS bit4 to clear it, rewrite INT_ENABLE=0x02 and CONTROL=0x12, and arm IRQ again (source: datasheet section 10, hint topic "a brown-out is silent").
Expect: por-recovery green, maybe all pass.
Result: 23/23, verdict=pass! FAULT POR 4.9 ms after brownout, first FIFO_PUSH 10.7 ms after, 2980 sample lines all match, worst T error 802 us, 0 overruns.
Feeling: confidence 5/5, frustration 0/5. Cool sim. The T error was under half the limit, no idea why it's 802 us but it passed. Done in about an hour.
BLOCK DONE