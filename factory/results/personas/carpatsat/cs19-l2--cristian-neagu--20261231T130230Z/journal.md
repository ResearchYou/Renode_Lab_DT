# Journal of Cristian Neagu

## Block 1, run 1 (~min 0)
Skimmed problem.md and the three empty stubs. Wrote planner as predicted-charge-with-payload-off, reserve 18 with 2 points hysteresis; record writes both MRAM copies with generation and CRC using shared static generation restored on load; fault counts 3 consecutive >4.0 W EPS reports (so 2 inrush reports don't trip) and ADCS 500 ms silence off for 1 s.
Expect: host tests pass, some bench checks red first time.
Feeling: confidence 3/5, frustration 1/5. Let's see the report.
Result: every single check green on run 1! 16/16, 34/34 points. R11 worst 57.55 %, R12 58.2 % of best, R14 latch-up 2 ms, R15 525 ms.
Feeling: confidence 5/5, frustration 1/5. Nice, one-shot.
Next: done, session passed.
BLOCK DONE

