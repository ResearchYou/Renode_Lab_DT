# Journal of Cristian Neagu

## Block 1 (~min 20)
Skimmed problem.md; it literally gives the formulas for the pure functions, so I copied them straight in (source: problem.md "The pure functions"). Used integer sqrt for the shape peak and double sqrt for intervals.
Ran `check`: 24/24 green, host-tests done. Took 59 typed lines and ~23.6 min because I was over the 50-line pace.
Feeling: good, 4/5 confidence, minor annoyance that there are five separate pure functions to type before anything runs on the twin.
Next: timer setup in slidestage.c, then timer step loop.
BLOCK DONE

## Block 2, run 1 (~min 32)
Wrote slidestage.c: TIM2 at 1 us, interrupt pulses STEP, enable/dir, soft limits, pause on reversal, answer after last pulse. `check` compiles and host tests still 24/24. Typing 79 lines.
Expect: most checks green; maybe timing/interval or idle issues.
Result: run-twin passed everything first try, 25/25, 13/13 checks. All green. Twin was busy 6 min of waiting but that's not counted.
Feeling: great, 5/5. Fast loop for a change — one twin run total, though the pure-functions wall of formulas was tedious.
Next: done, collect the points.
BLOCK DONE

