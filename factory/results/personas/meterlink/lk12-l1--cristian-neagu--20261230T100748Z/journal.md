# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md, copied the CRC/esc/frame structure straight from the examples. Wrote ml_fcs (X25 tableless), ml_build with stuffing, ml_rx_byte with flag resync and CRC check. Then meterlink.c: connect -> accepted, disconnect -> accepted, else refuse when not connected; reassemble request, send ready for partial frames, answer read in one info frame, R/S modulo 8. Didn't reread the whole thing. Going to run the twin and see which checks are red first.
Feeling: confidence 3/5, frustration 1/5. It's 2am, just want green checks.

## Block 1, run 1 (~min 34)
First go hit the typing allowance (177 lines!) so I crammed both files tighter to 85 lines. Then ran the twin anyway.
Result: 22/22, all 10 checks green on the first run. Build, host tests, framing, connect, reads, split, sequence, ignores all pass.
Feeling: confidence 5/5, frustration 1/5. Nice, pizza time. The typing meter charging 34 minutes for 85 lines is annoying but whatever, it's green.
Next: none, done.
BLOCK DONE