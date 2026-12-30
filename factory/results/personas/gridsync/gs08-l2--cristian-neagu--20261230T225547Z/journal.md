# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md sections 3-4 (source: problem.md). Filled in bmca_compare (field order), a masters table with 2 s timeout, a 5-sample median per direction in filter with asymmetry subtracted, servo_hold returns integral_ppb, quality_lost returns HOLDOVER only if it was locked. Feels like the obvious pattern-match of the TODOs. Typed a bit too much (hit 100 lines, had to revert quality.c for next block, this block now costs 40 min). Next: run check to see the sample tests.
Result: all sample checks green, including asymmetry offset 1200. quality_lost still the starter stub, I reverted it to keep under the typing allowance.
Feeling: confidence 3/5, frustration 2/5. Annoyed the edit counter charged me 100 lines, block ate 40 minutes.
Next: put quality_lost back and run the twin.

## Block 2, run 1 (~min 40)
Doing: put back quality_lost (HOLDOVER only if we were locked, clear on next update) (source: problem.md quality glossary).
Expect: native-tests pass, maybe some run checks fail on timing/gains.
Next: run-twin.
Result: 31/31, all 15 checks green on the first twin run. Host suite 115/115. Fastest path was just filling the five TODOs; 5-sample median per direction worked with the stock gains.
Feeling: confidence 5/5, frustration 1/5. Done, going for pizza.
Next: stop, collect points.

BLOCK DONE

