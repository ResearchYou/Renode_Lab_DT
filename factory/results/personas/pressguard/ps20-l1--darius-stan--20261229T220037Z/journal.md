# Journal of Darius Stan

## Block 1 (~min 0-38)
Started by skimming problem.md for the examples and TODOs. Saw I only need to write twohand.c, valvemon.c, crossmon.c (source: problem.md "Your TODOs"). Wrote the whole twohand thing: both buttons within 500 ms, release stops, need_release for anti-tie-down. Did not realize writing the whole file would count as 38 typed lines and eat 38 minutes! Ran `check` (source: problem.md "How to run"): 18 pass, 6 fail. twohand checks all green, plus the whole cycle and e-stop checks are green. Remaining fails are valvemon (2+1) and crossmon (2+1). Feeling: confidence 3/5, frustration 2/5, the twin says my twohand is good but typing budget is scary. Next block: write valvemon.c, then crossmon.c, keep it short.
BLOCK DONE

## Block 2 (~min 38-66)
Wrote valvemon.c: switch agrees when closed != command, fault after 30 ms disagreement, stays latched, reset edge clears only if it agrees. Ran `check`: 21 pass, 3 fail. valvemon tests green now, only crossmon left. Feeling: confidence 4/5, frustration 3/5 about the typing limit — 28 lines used, only 12 left, not enough to rewrite crossmon, so I stop here instead of getting my code rejected.
Next: write crossmon.c next block with short lines.
BLOCK DONE

## Block 3 (~min 66, run 1)
Wrote crossmon.c: build XSTATE with incrementing seq and tx connection id; rx checks length, CRC with partner id, and next seq (wrong seq makes it resync on next good one); compare checks partner valve decision and silence beyond 20 ms. First I was 6 lines over the 40-line allowance so I squashed some lines together. Ran `check`: 24 pass, 0 fail! Now running the twin for the real verdict.
Expect: all 3 modules do their job in simulation, maybe some edge timing thing fails.
Result: first run PASSED everything, 17/17, 100/100! native suite 31 failed=0, production 7 strokes, curtain stop margin 36 ms, share 7 ms. Cool sim tho.
Feeling: confidence 5/5, very happy, slightly annoyed it took 3 blocks mostly because of the typing limit.
Next: done, write feedback.
BLOCK DONE

