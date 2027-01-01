# Journal of Ioana Popescu

## Block 1, start (~min 0)
Doing: read the problem and the datasheet once, section by section. Started with the two pure functions: CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) and the section 9 compensation with 64-bit intermediates. In compensate I used int64_t for products so c4*dPdT etc do not overflow 32 bits (source: DATASHEET.md section 9 "do not fit in 32 bits").
Expect: host check passes the worked example CRC 0x4992 and P=101325 T=2150.
Result: `check` says "tm24 host suite: all checks passed", both worked examples green.
Feeling: confidence 4/5, frustration 1/5. The formula was ok once I used long long for the products.
Next block: finish `tm24_run` with the 100 ms single-shot sampling loop.

Wrote the start of `tm24_run` too: soft reset, wait quiet time, retry CHIP_ID, READ PROM in one 25-byte frame, CRC check, FAULT PROM on mismatch, then parse calibration (source: DATASHEET.md sections 3, 4, 6, 10). I put a temporary sleep loop where sampling will go.
Feeling: tired but ok; the startup wait of 250 ms is a guess from section 10 "up to 200 ms". Not sure if reset should come before that wait, but I wanted the reset not ignored.
## Block 2, start (~min 40)
Doing: replaced the temporary sleep with the sampling loop: every 100 ms absolute time, write CONTROL = 0x0D (single shot, OSR 8), sleep 5 ms for the 4.1 ms conversion (source: DATASHEET.md table 3), read 6 raw bytes in one 7-byte frame from 0x10, sign-extend 24-bit values, compensate and print `T=... P=... C=...` (source: problem.md sections 2, 3).
Expect: build passes, line every 100 ms with correct P and C, FAULT PROM in the bad run.
Result: run-twin PASSED all 12 checks, 18/18 points! 98 lines exact P/C, worst T error 500 us, no BUSY_READ, FAULT PROM in run B.
Feeling: relief, confidence 5/5, frustration 1/5. I kept waiting for something to go red and nothing did.
Next: done, just write the feedback.
BLOCK DONE

