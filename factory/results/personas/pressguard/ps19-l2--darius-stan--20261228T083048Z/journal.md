# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md for the examples and TODOs. Only pg_codec.c (TODO 1) and supervision.c (TODO 2) are mine. Ran check: 14 pass, 10 fail, mostly CRC and supervision, plus stroke failing because telegram acceptance is stubbed.
Plan: fill in the CRC/build/check/classify and supervision functions in big compact lines to stay under the typing budget. Expect sample suite green for those checks.
Feeling: confidence 3/5, impatience 4/5. Too much text in the problem, but the worked INPUT example is clear.

## Block 1, ~min 26
Doing: wrote pg_crc32/pg_crc32_conn, build/check functions for INPUT/OUTPUT/XSTATE, pg_classify, and all of supervision.c (sync, seq, error counts, 30 ms watchdog, passivation, reset falling-edge reintegration after 2 valid telegrams).
Expect: sample suite all green.
Result: first check had misleading-indentation warnings from my one-liners; added braces. Now SUMMARY pass=24 fail=0.
Feeling: confidence 4/5, pretty good. Compact lines worked and stayed under typing budget.
Next: run the twin on the full simulation and read which of the 17 checks still fail.

BLOCK DONE

## Block 2, run 1 (~min 26)
Doing: submit the code from block 1 on the twin, like pressing Run.
Expect: native suite passes in firmware; most other checks maybe green, something probably still red.
Feeling: confidence 3/5, curious what the verdict says.

## Block 2, run 1 result (~min 30)
Result: all 17 checks PASS, score 100/100, 7 strokes in P, native hidden suite 167/0. F1-F8 valve-off all within bounds, E1-E3 and V1 lockouts fine, X1 and crosslink reject fine.
Feeling: confidence 5/5, surprised it was one-shot. The worked example and headers had everything; the huge problem text was mostly noise.
Next: done, write feedback.