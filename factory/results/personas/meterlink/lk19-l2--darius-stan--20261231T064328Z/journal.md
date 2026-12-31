# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md looking for examples. So it's like a modulo-8 counter problem in Python: ml_may_send counts unacked frames `(vs - va) % 8`, ml_acked counts how far `nr` moved from `va` if it was actually sent. The C starter even has the TODO comments telling me exactly where. The tests have examples: may_send(1,6,4)=true, (2,6,4)=false; acked(7,6,2)=1, (2,6,2)=4, (3,6,2)=0.
Doing: write the two small functions in ml_frame.c.
Expect: host tests green.
Result: `check` says 5 cases, 5 passed. Nice, host-tests green. The two modulo formulas worked first try.
Feeling: confidence 3/5, frustration 1/5. Python brain likes mod 8. But the rest (window, timer, not-ready) is a lot of state and the C types/pointers are still fuzzy.
Next: read meterlink.c properly and see what the twin says.

BLOCK DONE

## Block 2, start (~min 20)
Read meterlink.c and the level 2 rules again. The starter only sends one frame and has no window/timer. I need:
- remember window and max field from connect
- keep sent frames so I can resend them (array indexed by S, 0..7)
- send chunks while window open, pause on RNR, resend on RR/timeout
- repeated request (wrong S) just gets RR
- 2 s idle already mostly there
Doing: first add the new state variables and the ack/timer helper functions. Won't compile cleanly until next block, so no run yet.
Expect: next block finishes pump/resend and handler.
Feeling: confidence 2/5, frustration 2/5. Lots of global variables and C arrays, feels fragile but the mod-8 stuff is fine.
Result: added `window`, `max_info`, `va`, `not_ready`, sent-frame arrays and the retransmit timer deadline. Wrote `arm_tx`, `take_ack`, `resend_outstanding`. Still no `pump()` and `handle_frame` isn't hooked up, so not runnable yet. Ran out of block's typing pace at 35 lines.
Next: write pump() to send chunks up to max_info while may_send, and hook the handler.

BLOCK DONE

## Block 3, start (~min 55)
Doing: add `pump()` to send chunks of `msg` up to `max_info` while `ml_may_send` is true, and reset/new state in connect/disconnect. Then wire the S-frame and I-frame acknowledgement handling.
Expect: after this block the code may still not run; need ml_run timer. Confidence 2/5, tired but the window logic is basically a `while may_send` loop like a queue.
Result: wrote pump(), resets in connect/disconnect, RNR pause and RR resume, and ack taking. Hit the 40-line hard limit and had to squeeze lines together to fit. Still TODO: I-frame N(R) handling, sending the whole answer with pump, and the timer in ml_run. Not runnable yet.
Feeling: confidence 2/5, frustration 3/5. The line budget is annoying when replacing a whole function.

BLOCK DONE

## Block 4, start (~min 95)
Doing: hooked up I-frame N(R) ack, replaced the single-frame send with `pump()`, and added the retransmit timer check + wait time in `ml_run`, plus clearing tx on idle end.
Expect: maybe compiles, some checks green (long, frame-size, window-limit). Might still be bugs.
Result: first twin submission: 44/44 points, all 18 checks PASS! Build and host tests also green (1207 cases). The window/timer logic worked first time once wired.
Feeling: confidence 5/5, frustration 0/5. Adrenaline hit. C arrays and globals were annoying but the mod-8 queue idea from Python carried it. The problem statement examples + TODO comments were actually enough.
Next: done.

BLOCK DONE

