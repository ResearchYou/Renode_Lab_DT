# Journal of Darius Stan

## Block 1, minute 0
Read the problem, skimmed for examples (there are packet layouts, no sample tests). Four C files to fill. I know Python but C is weird with bytes and types. Starting with the two easiest: building the header bytes and filling housekeeping. Source: problem.md "Packet layouts" and comments in ccsds.c/housekeeping.c.
Expect: build maybe passes, host tests for other two files fail.
Feeling: confidence 2/5, frustration 2/5.
Next: write ccsds.c and housekeeping.c.

## Block 1, minute ~28
Did: wrote ccsds.c (header bytes + seq wrap + parse) and housekeeping.c (big-endian fields) following the comments in the stubs and problem.md layouts. Also read main.c to see how functions are called. Source: firmware/src/*.c comments, main.c.
Expect: build ok, telecommand/modes host tests still red.
Feeling: confidence 2/5, frustration 2/5. C byte shifting is ok but I'm slow. At 28 typed lines already, stopping this block.
Next: telecommand.c MAC/counter checks.
BLOCK DONE

## Block 2, minute 28
Doing: telecommand.c checks in order length(1), APID(2), MAC(3), counter window +1..+64 wrapping(4), opcode(5), SET_MODE state(6). Bad length p[4..5] must be 13 for 20 bytes. Source: problem.md "Telecommand checks in order" and stub comment.
Expect: host tests for tc_check mostly pass.
Feeling: confidence 3/5, the MAC call is given so it's mostly ifs.
Result: also wrote modes.c (SAFE trip, leave_safe, calm/fast counters, switch table).
Next: run-twin to see the verdict, like submitting to Codeforces.
Result: one shot, 24/24 points, all 11 checks green! The stub comments spelled out the flags and order, so my Python-style ifs translated fine. Host 66/66.
Feeling: confidence 5/5, surprised it was first-try AC. Cool sim tho.
Next: done.
BLOCK DONE

