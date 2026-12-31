# Journal of Darius Stan

## Block 1 (~min 0-20)
Read problem.md, mostly skimmed the packet stuff (level 1 already done), looked at the 3 empty files. Wrote planner.c using the "predict charge at eclipse with payload off" idea: 60.4 + 19 reserve, tiny hysteresis (2 points on/off). Was going to write record.c too but typed too many lines for one block, so reverted record.c to empty to fit the 40-line limit; planner is 17 typed lines.
Feeling: confidence 2/5, not sure about the watts-to-percent conversion, guessed 0.36 points per W*s. Tired already, lots of text.
Next: write record.c, then fault.c, then run the twin.

## Block 2 (~min 20, 32 min typing charge)
Wrote record.c: read both copies, check crc and reserved, load higher valid generation (A on tie). Store reads current max generation, writes same new generation + CRC to both A and B. Used the crc32 given.
Feeling: confidence 3/5. C pointers still feel weird but the pattern from the stub comments was clear.
Next: fault.c, then run-twin.

## Block 3 (~min 52, 34 min typing charge)
Wrote fault.c: 3 consecutive payload_w10 > 40 latches payload off 2000 ms; inrush is only 2 reports. ADCS silence >= 500 ms since last rate while on switches it off 1000 ms, 400 ms gap ignored.
Expect: host suite maybe mostly green; planner/record/fault tests.
Feeling: confidence 3/5, winging the exact timing.
Next: run-twin.
Result: run-twin passed everything, 16/16 checks, 34/34 points, host 104/104. R11 worst 58.2%, R12 65.2% of best, R14 latch 6 ms off, R15 silence 527 ms.
Feeling: surprised and happy, confidence 5/5. First try full pass, no hints needed. Cool sim tho.
Next: done.

BLOCK DONE