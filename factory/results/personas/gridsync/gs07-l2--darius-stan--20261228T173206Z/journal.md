# Journal — Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md looking for examples. Five TODO functions in firmware/src. Read the code and test_samples.c. No C pointers experience but the tests show what is wanted. Starting with the master comparison functions because problem says without a master nothing runs (source: problem.md section 7). Plan: bmca_compare, masters_announce, masters_best now, then filter/asymmetry/servo/holdover next block.

## Block 1, check 1 (~min 15)
Doing: filled in bmca_compare (compare fields in order, memcmp id), masters table 16 slots with 2000 ms timeout, and masters_best.
Expect: compare tests green, offset with asymmetry still red because filter not touched.
Result: compare ok, offset got 2200 want 1200. I had left exchange_offset unchanged. Test comment says 1000 asymmetry and true 1200, and got 2200, so subtract asymmetry (source: test_samples.c comment and glossary formula).
Feeling: confidence 3/5, frustration 2/5. C is weird but the test tells me the answer fast.

## Block 1, check 2 (~min 20)
Doing: changed filter to exchange_offset(in) - asymmetry_ns.
Expect: all sample tests green.
Result: 0 failed. Cool.
Feeling: confidence 4/5, frustration 1/5. Still need median filter, holdover and HOLDOVER quality.
Next: median for late messages, servo_hold, quality_lost, then first twin run.
BLOCK DONE

## Block 2, before run 1 (~min 45)
Doing: added 5-sample median filter (after asymmetry), servo_hold returns integral_ppb, quality_lost returns HOLDOVER if it was locked else UNSYNC (source: problem.md sections 4 and glossary).
Expect: build/native green, acquire/locked should work; maybe some checks red.
Result: check 0 failed. Submitting to twin now.
Feeling: confidence 3/5, frustration 1/5.
Result: 15/15 checks pass, 31/31 points, first run! acquire 6.77s, holdover error max 0.384us, recovery 1.00s.
Feeling: confidence 5/5, frustration 1/5. Cool sim, guessed the median size and holdover right.
BLOCK DONE