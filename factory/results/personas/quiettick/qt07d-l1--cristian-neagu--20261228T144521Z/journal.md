# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md. Wrote CRC/parse/build/grid_next from the frame table and the pure-function
examples. For app.c: byte ISR collects 7 bytes and posts to msgq; main sends answer. Pulse ISR
reads/clears register and accumulates count. A second thread sleeps until the next grid tick and
reads temperature. Expect: host tests pass, maybe some twin issues around start timing or ISR safety.

## Block 1, run 1 (~min 29)
Doing: host tests all 20 pass. Running twin.
Expect: hopefully green or first red check about timing/answers.
Result: build failed, duplicate 'static' at K_MSGQ_DEFINE line. My bad, macro already has static. Removed it.
Feeling: annoyance 3/5, fatigue 1/5. Wasted a run on a one-word compile error.
Next: rerun.

## Block 1, run 2 (~min 33)
Doing: removed duplicate static, reran.
Result: 21/21 all green! Answers, deadline, pulses, temp, grid, idle all pass.
Feeling: happy 5/5, relief. Fast green loop.
BLOCK DONE