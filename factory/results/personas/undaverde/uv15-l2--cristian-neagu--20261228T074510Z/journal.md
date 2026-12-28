# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md once, mostly the table and worked examples. Four files, grader takes only those. frame.c is empty CRC/parser — that's pure code, easy points (build/host-tests/trusted-inputs + bus-filter). I know bits from Go, "polynomial 0x1021 start 0xFFFF no reflect no xor" is the usual CRC16 loop. I'll write standard bitwise loop using 0x29B1 check value. Then frame_parse: length = 3 + len + 2, reject len>16 or mismatch, check CRC high byte first. Doing that first, then check.
Feeling: confidence 4/5 on CRC, 2/5 on the control timing stuff.

## Block 1, before run 1 (~min 39)
Wrote frame.c CRC/parse (source: problem.md "Frames"; bitwise CRC-16/CCITT-FALSE, check value 0x29B1) and added level-2 stuff to control.c: collect bus bytes, parse frames, SYNC updates a corridor clock with slew_ppm, ignore bad CRC/wrong addr, hold all-red until corridor_phase<=5 before MAIN green, fault line sets fail flash until valid RESET then restart. Host check passed 9/9.
Expect: build/host green, hopefully corridor-offset and fail-safe green; something will be red on timing or holdover.
Typing was heavy this block (98 lines -> 39 min). Note to self: don't rewrite whole files in one block.

## Block 1, after run 1 (~min 42)
Result: 34/34, 17/17 checks, first twin run. MAIN green off offset 2.51 ms, cycle change 1.20 ms, silence 1.80 ms, green wave 0.999, fault flash 0.8 ms after fault. Host tests 80/80. Didn't even need a hint.
Feeling: confidence 5/5, very happy. The loop was quick but weird typing budget charged 39 min for writing ~100 lines in one go — annoying, felt penalized for writing a file fast.
Next: done, take the points.
BLOCK DONE