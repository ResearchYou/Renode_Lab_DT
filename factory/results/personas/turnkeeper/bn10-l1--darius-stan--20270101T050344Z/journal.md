# Journal of Darius Stan

## Block 1, start (~min 0)
Doing: skimmed problem.md for examples, saw the frame table. Wrote the CRC and frame build/receive stuff in tk_frame.c in one go, mostly copying the byte layout from the table (source: problem.md "A frame"). The C pointer/type stuff is annoying but the Python logic is easy (xor and shifts).
Expect: host tests pass.
Result: ran `check`, it said 40/40 typed lines (already at allowance, ugh, costs 40 min), then all 18 host tests passed.
Feeling: confidence 4/5, frustration 2/5. Ok that was easier than expected, but 40 minutes gone for one file.
Next: write the node in turnkeeper.c, start with token/poll/request basic, then slow points.
## Block 2, before run 1 (~min 45)
Doing: wrote the node loop: read bytes, parse frames, answer token (send queued report then token), answer poll, answer fast requests with point_read, postpone slow ones. Slow value later not done yet.
Expect: basic checks maybe some green; postponed check should pass, deferred will be red.
Feeling: confidence 3/5, frustration 2/5. Not sure what frames the twin sends.
Result: 15 of 16 checks green, 35/38 points. Only deferred fails: slow point 212 from station 6 never got its value.
Feeling: confidence 4/5, frustration 1/5. Cool sim, almost everything worked first try.
Next: need a worker thread to do the slow read and send the value on a later token.
## Block 3, before run 2 (~min 75)
Doing: added a slow worker thread per slow request (up to 4) that sleeps in tk_point_read, stores the value; on a token send one ready deferred value before reports, else report, then token.
Expect: deferred check now passes, all 16 green.
Feeling: confidence 3/5, frustration 3/5. Threads in C are new to me, not sure about the locking but copied the idea of irq_lock from tk_io.c.
Result: all 16 checks green, 38/38 points, verdict pass. Deferred now passes.
Feeling: confidence 5/5, frustration 0/5. Cool, done. The C and threads stuff was not as scary as it looked, but the problem statement was way too much text.
BLOCK DONE

