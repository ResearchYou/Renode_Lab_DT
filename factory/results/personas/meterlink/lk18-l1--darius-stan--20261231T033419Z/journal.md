# Journal of Darius Stan

## Block 1, check 1 (~min 38)
Doing: read problem.md examples, wrote ml_fcs (CRC from the polynomial text), ml_build (stuff 7e/7d, add check), ml_rx_byte (flag framing, unstuff, check CRC). Source: problem.md "The frame" and examples E1-E4.
Expect: host tests green.
Result: all 3 host cases passed. Spent way too long fighting the typing limit (38 lines, had to squash code onto fewer lines because I first wrote 78 lines like normal Python style). Annoyed by that, not by the CRC.
Feeling: confidence 3/5, frustration 4/5. "too much text" in the statement; the examples are what saved me.
Next: write ml_run in meterlink.c: connect/disconnect accepted, refused otherwise, then read request and answer.
BLOCK DONE

## Block 2, run 1 (~min 74)
Doing: wrote ml_run: connect -> accepted (reset S/R), disconnect -> accepted, refused when not connected, info frames reassembled (need = 2 + length byte), repeated NS -> RR only, answer 81 .. reg .. len + value, idle timeout 2 s with ml_byte_get 10 ms waits. Source: problem.md "The rules" R2-R15 and examples E3-E5.
Expect: maybe build, host-tests, framing green; not sure about split/sequence/once/idle.
Feeling: confidence 2/5, frustration 3/5; this C state machine is a lot to hold in my head and I had to squeeze lines again.
Next: run twin and look at first red check.

## Block 2, run 1 result (~min 74)
Result: 27/27, all 12 checks green on the first submit. Guess the examples were enough this time.
Feeling: confidence 5/5, surprise 5/5. Cool, done. Still think the statement is too long, but the examples E1-E5 basically gave the byte formats.
BLOCK DONE

