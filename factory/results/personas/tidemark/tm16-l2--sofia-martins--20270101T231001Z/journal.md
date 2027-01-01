# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading `problem/problem.md` and `problem/DATASHEET.md` carefully. This is a lot of new wording. I write down what I think the symbols mean and which abbreviations are not explained in the text itself.

Abbreviations / terms:
- SPI = Serial Peripheral Interface (expanded in problem.md), CS = chip select (expanded in helper table), MOSI/MISO/SCLK: not expanded anywhere, I know MOSI/MISO/SCLK from Arduino/SPI basics.
- FIFO = First In, First Out buffer (expanded). IRQ = interrupt request (expanded). UART, ELF, PROM, CRC are expanded.
- MSB / LSB (datasheet section 2): not expanded, I assume most/least significant bit.
- CPOL / CPHA: not expanded; datasheet says mode 0, idle low / sampled rising, so I take that literally.
- POR: never written out as "power-on reset" in full; only "power-on" and the flag POR_SEEN. I assume POR = power-on reset.
- W1C = write 1 to clear (explained in the register table).
- hPa (section 1): not expanded; I know pressure units, 100 Pa = 1 hPa.
- OSR = oversampling ratio (explained). OS codes 0..6 in section 3/7.
- degC / centi-degC: C is hundredths of a degree Celsius.

Maths for `tm24_fifo_times`:
Problem section 1 says `t_wm_ms` is the completion time of the newest of the n samples, oldest first, consecutive samples 10 ms apart (continuous period = 10.0 ms, datasheet section 7).
So out_ms[k] = t_wm_ms - 10 * (n - 1 - k), for k = 0..n-1 (oldest at k=0).
Note: datasheet section 8 "general rule" says a watermark at t followed by drain of n samples has newest at t + 10(n-4), which looks different, but that is because there t is the interrupt instant; the function takes the newest completion time directly. The sample test agrees: fifo_times(1234, 4) -> 1204,1214,1224,1234; fifo_times(500,1) -> 500; fifo_times(1000,16) -> 850..1000.

Doing: implement only `tm24_fifo_times` first (small pure function).
Expect: host suite passes; then run twin once to see the starter's FAULT ID baseline.

## Block 1, check and run 1 (~min 8)
Doing: ran `check` after writing the `tm24_fifo_times` loop out_ms[k] = t_wm_ms - 10*(n-1-k).
Result: `tm24 host suite: all checks passed`.
Then ran `run-twin` once on the starter baseline. Seed 88305694 this time.
Result: build/host/trusted/run-completes/reset-timing/protocol pass (6/23). It fails at CHIP_ID: frame 2 at 4503 us returned rx=0xff; the chip's 0xFF boot window ended at 23000 us. Brown-out is at 16348112 us (16.348 s). The report says T tolerance is 1.5 ms, FIFO_PUSH limit >= 750 over the run.
Feeling: confidence 3/5, frustration 2/5. The wording is heavy, but the report sentences are clear and tell me exact numbers (23000 us window, limit 1.5 ms on T). I am not sure yet how to phrase the FIFO time for samples arriving after the interrupt (n > 4) — I will re-read section 8 before coding that.
Next: implement boot retry for CHIP_ID, then check STATUS/POR clear and continuous configuration, and only then the FIFO interrupt handler.

## Block 2, start (~min 20)
Plan: the report said the chip answers 0xFF until 23000 us after power-on, and the starter reads CHIP_ID once. I will keep asking CHIP_ID every 5 ms (sleep so the emulator is not busy) up to 1 s; if it still is not 0x24, print FAULT ID and stop. The chip's boot window in datasheet section 10 is "up to 200 ms", so 1 s is plenty. When it answers, continue immediately to the PROM and configuration so the first data line can be within 100 ms of the valid CHIP_ID.
Also after the PROM CRC is good, read STATUS: at power-on POR_SEEN is set (reset value 0x10) and must be cleared by writing 1 to bit 4, with no FAULT POR line. I will only clear it after the CRC check so a damaged PROM run makes no configuration write after FAULT PROM.

Doing: retry loop for CHIP_ID and silent POR_SEEN clear after the PROM check.
Expect: identity and prom-crc checks pass; continuous-mode checks still fail because the starter still does single shots.
Feeling: confidence 3/5, frustration 2/5. I am taking this slowly because writing to STATUS before the CRC check might violate R12.

## Block 2, check and run 2 (~min 29)
Doing: ran `check` (host suite all passed) and `run-twin` (seed 1587428939).
Result: 11/23, 3 checks fixed: identity, prom-crc, boot-retry. In this draw the boot window ended at 74000 us; CHIP_ID 0x24 was read at 76002 us and the first data line at 83003 us (9 ms later). Run B damaged PROM printed one FAULT PROM at 4504 us with no data or write after the PROM read. Still failing: fifo-config, fifo-drain, fifo-overrun, fifo-samples (starter single-shot lines have no FIFO_POP), por-recovery (brown-out at 11203329 us).
Feeling: confidence 3/5, frustration 2/5. I did not notice a report line saying the silent POR_SEEN clear was wrong, and reset-timing/protocol still pass. The next part is the real new work: interrupt handler, continuous mode, FIFO drain and T times. I need to think carefully about "whose time is it" (T must be within 1.5 ms) before writing it.

## Block 3, start (~min 40)
Maths for the interrupt handler:
- The watermark IRQ rises when the 4th sample is appended. Let tm24_irq_time_ms() be t_irq (ms).
- If the handler drains n samples (n>=4; usually 4, maybe 5 if late), datasheet section 8 says the newest completed at t_irq + 10*(n-4) ms, each older one 10 ms before. So I call tm24_fifo_times(t_irq + 10*(n-4), n, times), which gives oldest first spaced by 10 ms. That answers "whose time is it": t_irq is the 4th sample's completion, not the newest when n>4.
- Order: in the handler read FIFO_LEVEL, then ONE FIFO_DATA frame with 1 + 6*n bytes (max 1+96=97), parse P then T (24-bit signed, big-endian, pressure first), re-arm the IRQ line, then print. The print is after the drain so printing cannot delay taking samples out of the FIFO.
- Configure: install handler, INT_ENABLE bit1 = 0x02 (watermark), CONTROL = MODE continuous (2) | OSR 16 code 4 << 2 = 0x12. Main loop polls STATUS every 5 ms; if POR_SEEN appears, print FAULT POR, clear it, and rewrite INT_ENABLE and CONTROL (brown-out loses configuration). 5 ms detection + 35.8 ms to the 4th sample is under the 100 ms recovery limit.

Doing: add FIFO handler, continuous configuration, and POR poll/recovery.
Expect: fifo-config/drain/overrun/samples pass, and por-recovery pass with one FAULT POR near the brown-out.
Feeling: confidence 3/5, frustration 3/5. I am nervous about sharing the SPI lock between the handler and the main STATUS polling, and about exact millisecond rounding of T.

## Block 3, check and run 3 (~min 52)
Doing: wrote the FIFO IRQ handler, continuous mode configuration (INT_ENABLE bit1 then CONTROL 0x12), and the 5 ms POR poll/recovery. Ran `check` (host suite passed) then `run-twin` (seed 978639237).
Result: 23/23, all 14 checks pass. Details from the report:
- fifo-config: CONT_START 5800/10000, 748 IRQ 1 edges all at FIFO level 4.
- fifo-drain: 748 FIFO_DATA frames paired with IRQ 1, worst IRQ->FRAME_START 18 us <= 5000 us.
- fifo-overrun: 2997 pushes, 0 overruns, max FIFO level 4.
- fifo-samples: 2992 lines match FIFO_POP in order, P/C exact, worst T error 803 us <= 1500 us. The time formula t_irq + 10*(n-4) was right.
- por-recovery: FAULT POR 4354 us after BROWNOUT, first new FIFO_PUSH 10153 us after, STATUS_CLEAR por=1.
- boot-retry: CHIP_ID 0x24 at 21003 us, first data line at 56806 us (36.8 ms after the 20000 us window ended).
Feeling: confidence 5/5, frustration 1/5. Huge relief. Writing the equations in the journal first (especially the newest = t_irq + 10*(n-4) offset and the 5 ms poll with 35.8 ms to watermark) made the implementation fit on the first twin run.
Notes for feedback: several abbreviations were never expanded (MOSI/MISO/SCLK, MSB/LSB, CPOL/CPHA, hPa, POR); the datasheet section 8 "general rule" wording for t_wm_ms looked different from the problem's function description, and I needed the sample test to be sure t_wm_ms is the newest completion time. "Configure in the chip's order" was also not obvious; I chose STATUS clear, then INT_ENABLE, then CONTROL.

BLOCK DONE