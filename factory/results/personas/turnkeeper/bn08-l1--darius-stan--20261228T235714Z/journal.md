# Journal of Darius Stan

## Block 1 (~min 0-38)
Read problem mostly examples/CRC section (source: problem.md). Wrote tk_frame.c CRC-8/CRC-16 and frame builder/receiver. First host check 15/18: frames with data failed because receiver compared CRC before the final inversion and didn't count data bytes in `have`. Fixed both, now 18/18 pass. Feeling: confidence 3/5, less scary than hardware. Next: write turnkeeper.c node loop and try the twin.
## Block 2, run 1 (~min 38+)
Wrote turnkeeper.c: answer polls, fast requests, postpone slow points and read them in helper threads, send one report/deferred on token then token to successor. Expect: maybe some checks green, likely bugs. Feeling: nervous, this is a lot of C. Result: all 16 checks and 38/38 points passed on first twin run. Honestly surprised the thread thing worked. Feeling: confidence 5/5, tired but happy.
BLOCK DONE

