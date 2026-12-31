# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md once top to bottom. A lot of new protocol stuff (HDLC, window, CRC). The starter already works for level 1, there are TODO(level 2) marks. I checked the header and the host tests to see what ml_may_send and ml_acked must return. For ml_may_send the outstanding count is (vs - va) mod 8, for ml_acked the distance from va to nr mod 8, zero if more than sent. I know modulo arithmetic from discrete math, so I am fairly confident (source: firmware/tests/test_frame.c cases for the two functions).
Next: run check to see host tests.

## Block 2 (~min 20)
Doing: host tests passed. Now starting level 2 in meterlink.c. Added state for window, max_info, va, per-sequence offsets, retransmission timer, plus reset_session, ack_frames and resend_all helpers (source: problem.md "The rules" R8-R13).
Expect: nothing runs yet, just building the pieces.
Feeling: confidence 3/5, a bit overwhelmed by all the rules but they follow the window idea.
Next: write pump() for the window and update handle_frame.

## Block 3 (~min 58)
Doing: wrote pump() (cuts answer by max_info and respects window), ack handling for S and I frames, not-ready pause and ready resend, connect now reads window and max_info and resets everything, disconnect resets too, answer calls pump() (source: problem.md R8-R12).
Expect: still need the retransmission timer in ml_run, so not ready to run yet. I typed exactly 50 lines this block, it says the block costs 40 minutes, of.
Feeling: confidence 2/5, worried I will run out of time; lots of state variables.
Next: update ml_run for idle expiry and 200 ms retransmission timer, then check.

## Block 4, run 1 (~min 100)
Doing: updated ml_run with idle expiry (2 s) clearing retransmission/paused state, 200 ms retransmission timer check via resend_all, and wait calculation for both timers. Host check passed 5/5. Now running twin for the first time.
Expect: maybe framing/connect/sequence still pass; what worries me is split/ignores/long/window/retransmit/idle-end and my use of msg buffer on repeated requests. Could be many red checks.
Result: all 18 checks green, 44/44 points, verdict pass! I am quite surprised it worked first try. Report says run reached 33.1 s.
Feeling: confidence 5/5, relief 5/5. Nu imi vine sa cred ca merge din prima.
Next: done, write feedback.
BLOCK DONE

