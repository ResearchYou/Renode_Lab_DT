# Journal of Cristian Neagu

## Block 1, run 1 (~min 0)
Doing: filled in tm24_fifo_times (10 ms spacing back from t_wm) and rewrote tm24_run for FIFO + watermark IRQ, boot retry on CHIP_ID, POR polling. Copied the level 1 reset/PROM flow.
Expect: host tests pass, run A maybe green-ish, then fix the first red check.
Result: not run yet.
Feeling: confidence 3/5, frustration 2/5. Lots of new chip stuff, mostly guessing at IRQ timing.
Result: 23/23, all 14 checks green first try. The IRQ drain, fifo_times and POR poll all matched what the grader wanted. Worst T error 801 us.
Feeling: confidence 5/5, frustration 1/5. Nice, one run and done, back to pizza. Typing 74 lines pushed this block to ~30 min though.
Next: none, done.

BLOCK DONE

