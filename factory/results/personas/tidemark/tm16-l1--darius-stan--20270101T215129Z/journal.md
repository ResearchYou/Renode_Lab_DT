# Journal of Darius Stan

## Block 1 (~min 0-24)
Doing: skimmed problem, saw only two functions matter for host tests. Wrote CRC loop from datasheet section 6 (poly 0x1021, init 0xFFFF) and the compensation formula from section 9 with long long variables so products don't overflow (source: problem/DATASHEET.md).
Expect: host check passes the worked example.
Result: `check` says "tm24 host suite: all checks passed". Cool.
Feeling: confidence 3/5, frustration 1/5. Python brain likes formulas, C with int64_t is okay so far.
Next: tm24_run is the scary hardware part. Maybe take a hint before writing it.

BLOCK DONE

## Block 2 (~min 24)
Doing: took hint 3 (answer starts at rx[1], one tm24_spi_xfer call). Wrote tm24_run: reset frame, sleep 2.8ms, poll CHIP_ID until 0x24 (give up with FAULT ID after ~300ms), read all 24 PROM bytes in one 25-byte frame, check CRC, then loop single-shot OSR8 every 100ms with 5ms wait before one 7-byte raw read, print T/P/C.
Result: full run passed 18/18 points, 12/12 checks on first try. FAULT PROM also worked in run B.
Expect: at least build, reset-timing, identity, prom-crc green. Maybe timing off on the first line.
Feeling: confidence 5/5, frustration 0/5. Honestly surprised it was clean, the hint about rx[1] saved me a dumb bug.

BLOCK DONE