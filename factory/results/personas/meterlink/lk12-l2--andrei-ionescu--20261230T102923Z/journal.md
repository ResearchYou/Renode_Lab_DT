# Journal of Andrei Ionescu

## Block 1, start (min 0)
Read the starter code first (ml_frame.c, meterlink.c) then skimmed problem.md. Level 1 is already there; level 2 is basically HDLC windowing: ml_may_send/ml_acked are inline, then rewrite meterlink.c with a send buffer, per-sequence slots for retransmit, 200 ms timer, peer RNR flag and 2 s idle timer. No Zephyr devicetree needed, just C. I'll write it in one pass and run the host check.
Feeling: confidence 4/5, annoyance 2/5 (another custom tiny HAL instead of a real stack, but fine).

## Block 1, before run 1 (~min 29)
Doing: implemented ml_may_send/ml_acked and the level 2 state machine in meterlink.c: window/max from connect, 8 slots for sent info frames, va/vs/outstanding, RNR pause, 200 ms retransmit timer, 2 s idle drop. Native sample tests are green (5/5), so the pure functions are fine.
Expect: long, frame-size, window-used, not-ready, retransmit, idle-end should mostly go green first try; maybe a timing edge or sequence bug.
Feeling: confidence 4/5, impatience 3/5. Typing was over pace (103 lines) so the block already costs 29 min, but I'd rather finish than split the rewrite.

## Block 1, after run 1 (~min 33)
Result: 44/44 points, 18/18 checks, pass on the first twin run. All the level 2 checks (long, frame-size, window-limit, window-used, not-ready, retransmit, once, idle-end) went green. No hints used, no compiler errors beyond none on native check.
Feeling: confidence 5/5, satisfaction 5/5. Clean, fast, exactly the kind of thing I expected; still think the custom stack is a bit toy-like compared to CANoe/AUTOSAR tooling, but the state machine maps cleanly to HDLC-style windowing.
Next: nothing left, session passed. Write feedback.

BLOCK DONE

