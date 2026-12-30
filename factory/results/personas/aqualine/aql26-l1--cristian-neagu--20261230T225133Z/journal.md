# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md, the four functions are tiny. Wrote all four at once in control.c: level hysteresis + overtemp, PI with anti-windup, storm latch with 2 s calm timer, alarm word/state. Copied structure straight from the bullet wording.
Expect: host tests pass, twin should mostly pass.

## Block 1, check + run 1 (~min 30)
Result: host tests all pass. First twin run 47/47 PASS, all 12 task checks green. Took 151 s wall, felt slow but the loop is fine. No hints needed.
Feeling: confidence 5/5, frustration 1/5 (the 100-line allowance warning before check was annoying — I had to compact code for free).
Next: done, take the leaderboard points.
BLOCK DONE

