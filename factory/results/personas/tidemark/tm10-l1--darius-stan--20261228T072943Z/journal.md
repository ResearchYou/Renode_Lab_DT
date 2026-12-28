# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed the problem. Long text, mostly hardware stuff. Took hint 2 right away (source: hint 2): start with the two pure functions. The examples in sections 6 and 9 have all the numbers, so I can copy the formulas. In C I need types: heard about int64_t in the header comment, hopefully that holds big numbers. CRC looks like a standard bit loop, I've done checksums in Python.
Doing: wrote tm24_prom_crc (0xFFFF init, poly 0x1021, 22 bytes) and tm24_compensate from the section 9 formula with cal indices 0..9.
Expect: host check passes the worked examples.
Result: check says "tm24 host suite: all checks passed" on first try. Nice, the formulas were copy-paste.
Feeling: confidence 4/5, frustration 1/5. The pure functions are just math, the rest (SPI frames, registers) is the scary part.
Next: write tm24_run: reset, wait 2.8 ms, read CHIP_ID, read PROM, check CRC, then loop sampling every 100 ms.
## Block 2, start (~min 20)
Took hint 3 and hint 4 (source: hints 3, 4). So: command byte + data all in one xfer, answer at rx[1]; soft reset is 0x5A to 0x0F, wait past 2.8 ms (sleep 3 ms).
Doing: wrote tm24_run with reset, sleep 3 ms, poll CHIP_ID until 0x24, read 24 PROM bytes in one frame, check CRC, then loop: single shot OSR 8, sleep 5 ms, read 6 raw bytes in one frame from 0x10, compensate and print. T is uptime before the raw read.
Expect: maybe build errors or red checks on my first submit. Let's run the twin.
Result: run 1 build failed: `TM24_REG_RESET` undeclared. Forgot the regs header (starter only included tm24.h). Added `#include "tm24_regs.h"`. Run 2: all 18/18 points, every check PASS! Took me 2 runs.
Feeling: confidence 5/5, frustration 0/5. Cool, the whole thing worked, even the timing checks. The hint about rx[1] and the quiet time was what made it work first try on the logic.
Next: nothing left at level 1, we got full points for the team. Maybe write feedback.
BLOCK DONE