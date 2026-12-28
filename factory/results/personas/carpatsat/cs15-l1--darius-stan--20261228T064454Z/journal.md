# Journal of Darius Stan

## Block 1 (~min 15)
Skimmed problem.md, mostly read packet layout tables and the examples. It's C but the header comments basically say what each function does. Wrote ccsds_build/ccsds_parse (shifting bytes big-endian) and hk_fill (just copy fields into 10 bytes, big-endian rate/counter). Did not run yet, other two files are still empty. The hardware/bit stuff is a lot; the byte packing looks like Python struct.pack.
Feeling: confidence 2/5, frustration 2/5.
Next: telecommand MAC/counter checks and modes logic.
BLOCK DONE

## Block 2, run 1 (~min 45)
Doing: filled telecommand checks in order length/APID/MAC/counter/opcode/state, using hmac_sha256 given. Filled modes with SAFE trip on soc<80, leave_safe, calm/fast counters and switch table.
Expect: compile and maybe some checks green, host tests probably explain what's wrong.
Result: all green on first run! 66/66 host cases, 11/11 checks, 24/24 points. kind of surprised the byte shifting and MAC all worked first try.
Feeling: confidence 5/5, frustration 1/5.
Next: done, nothing left to fix.
BLOCK DONE

