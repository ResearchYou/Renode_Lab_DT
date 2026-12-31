# Journal of Ioana Popescu

## Block 1, before first check (~min 8)
Doing: read the problem once, then wrote `ml_fcs` using the reflected CRC-16 from "The frame", and `ml_build` with flag, byte stuffing and low/high check byte.
Expect: `ml_fcs` and `ml_build` examples pass, `ml_rx_byte` still fails because it is the stub.
Feeling: confidence 2/5, anxiety 3/5. The CRC bit loop is a bit of a guess from the formula.
Next: run `check`.

## Block 1, after check (~min 20)
Result: `ml_fcs_examples` and `ml_build_examples` are green. `ml_rx_byte_examples` fails as expected since I have not written the receiver yet.
Feeling: confidence 3/5, relief that the CRC came out right first try.
Next: implement `ml_rx_byte` and run `check` again.
BLOCK DONE

## Block 2, before check (~min 33)
Doing: wrote `ml_rx_byte` as a state machine with flags, escape handling, length 4..68 check and FCS check; also filled in `ml_may_send` and `ml_acked` from their comments.
Expect: all host examples pass now.
Feeling: confidence 3/5, worry about the escaped-byte edge cases.
Next: run `check`.

## Block 2, after check (~min 40)
Result: all host examples pass, exit code 0.
Feeling: confidence 4/5, good that the host tests are green.
Next: write `ml_run` for connect, disconnect, requests and replies.
BLOCK DONE

## Block 3, before run (~min 55)
Doing: wrote the `ml_run` loop with byte waiting, 2 s idle timeout, connect/disconnect answered with accepted, and refused when not connected. Information requests are still a stub.
Expect: connect/disconnect checks maybe green; reads will fail because the info branch does nothing yet.
Feeling: confidence 2/5. Not sure about the 2 s timer and the exact control-byte masks.
Next: run the twin to see the report.

## Block 3, after run 1 (~min 79)
Result: build, host tests, framing and connect/refusal are green. Reads, split, sequence, ignores, once, idle-end are red because I still do not answer information frames. The build was clean.
Feeling: confidence 3/5. Good start, but the rest looks like a lot of code.
Next: add the information-frame branch (reassembly, ready, answer with R/S).
BLOCK DONE

## Block 4, before run (~min 95)
Doing: added reassembly of information frames, `ready` replies for non-final parts and repeated send numbers, and the read answer with format `81 reg_hi reg_lo len_hi len_lo value` using R=vr and S=vs.
Expect: reads, split, sequence and once should go green; maybe ignores and idle too.
Feeling: confidence 3/5, nervous about off-by-one in R/S and the repeated-frame handling.
Next: run the twin.

## Block 4, after run 2 (~min 110)
Result: all 27/27 points, every check green including reads, split, sequence, ignores, once and idle-end.
Feeling: confidence 5/5, very relieved it passed on the first full run. Still a little surprised the idle timeout and repeated-request guess worked.
Next: done, write feedback.
BLOCK DONE

