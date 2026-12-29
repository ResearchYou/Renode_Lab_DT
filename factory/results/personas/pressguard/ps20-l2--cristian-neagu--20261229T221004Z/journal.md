# Journal of Cristian Neagu

## Block 1, check 1 (~min 28)
Doing: skimmed problem, filled TODO 1 pg_codec.c (CRC-32, conn id folding, build/check for INPUT/OUTPUT/XSTATE, classify). Copied the CRC-16 loop shape and wired the connection id as 4 LE bytes ahead of the PDU.
Expect: codec tests green, supervision/stroke red until TODO 2.
Result: codec 3/3 PASS; supervision 3 FAIL, stroke/scan fail. SUMMARY pass=17 fail=7. Typing 69 lines -> block already costs 27.6 min.
Feeling: confidence 4/5, impatience 3/5. Codec was straightforward; the sample suite is fast, nice. Supervision stub obviously next.
Next: write supervision.c in block 2.
BLOCK DONE

## Block 2, check + run 1 (~min 48)
Doing: wrote supervision.c: classify input, record crc/sequence errors (count, last_error, passivate, clear synced/valid_run), 30 ms watchdog once per silence, ok needs 2 valid in a row, reintegrate only on reset falling edge after 2 valid.
Expect: all 24 sample checks green, then twin mostly green.
Result: `check` SUMMARY pass=24 fail=0.
Feeling: confidence 4/5, impatience 3/5. Codes compiled first try, good. Now the slow part: twin run.
Next: run-twin to see the 17 graded checks.
Result: run 1 PASS all 17 checks, 100/100, native 167/0. P produced 7 strokes, O2 margin 36 ms, shares 7 ms, F1-F8 all within bounds, E1-E3/D1/D2/V1/X1/XL1-6 green. Seed 1505511684.
Feeling: confidence 5/5, relief 5/5. Two files, one full run, 100/100. The sample suite + one real run was enough; the report is readable and the first red-check workflow didn't even get needed.
Next: done.
BLOCK DONE

