# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md and the datasheet sections 4, 6, 9. The CRC and compensation formulas are written straight in the datasheet, so I started with those two functions (they are tested natively and I did not want to lose time on the driver while these are wrong).

## Block 1, check 1 (~min 15)
Doing: wrote tm24_prom_crc (0xFFFF init, poly 0x1021, 22 bytes) and tm24_compensate with int64_t intermediates and arithmetic shifts.
Expect: host suite passes.
Result: `tm24 host suite: all checks passed`, 0 failures, 22 typed lines used.
Feeling: confidence 3/5, frustration 1/5. The formulas look fine, but I still have not sent any SPI frame and the register/timing rules look like a lot of details.
Next: write tm24_run: soft reset, wait quiet time, check CHIP_ID, read PROM in one frame, then the 100 ms single-shot loop.

BLOCK DONE

## Block 2, run 1 (~min 35)
Doing: wrote tm24_run. Waited 250 ms for power-on PROM load, soft reset 0x5A to RESET, waited 3 ms quiet time, polled CHIP_ID for 0x24, read all 24 PROM bytes in one 25-byte frame and checked CRC before reading cal, then single-shot OSR 8 every 100 ms with absolute tm24_sleep_until_ms, 5 ms wait, one 7-byte 0x90 read, compensation and print. Had to compress lines because block typed count was 63 over 50; brought it to 39.
Expect: maybe timing or line format issues, but rules look followed.
Result: all 12 checks passed, 18/18 points, run A 97 lines. T error worst 500 us. Both good and bad PROM runs passed.
Feeling: confidence 5/5, relief 5/5. I did not expect first try pass, the absolute schedule and one-frame raw read were the parts I worried about.
Next: done; maybe write feedback.

BLOCK DONE

