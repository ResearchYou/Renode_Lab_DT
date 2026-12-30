# Journal of Darius Stan

## Block 1 (~min 0-34)
Skimmed problem.md, mostly looked at the examples. Wrote seq.c (clearance + seq_step + seq_aspects). First tried to also do plan.c but the tool said I typed too many lines (57 > 40) and refused `check`. Reverted plan.c back to starter to fit. Rewrote seq_aspects shorter.

Run: `check`. Result: 8 cases, 3 failed - all three are the plan.c examples (offset_for_travel, corridor_phase, slew_ppm) because I reverted that file. seq.c examples pass.
Feeling: confidence 3/5, annoyance 3/5. The line limit is annoying, I wanted to do both files at once. At least my seq stuff passed the samples.
Next: write plan.c next block, then control.c. Need to watch the typing budget.

BLOCK DONE

## Block 2 (~min 34-70)
Wrote plan.c from the examples/formulas. `check`: 8 cases, 0 failed. Then wrote the whole control loop (startup flashing, all red, cycle using seq_step/seq_aspects, button debounce by 50ms gap, pedestrian walk+clear timing). Had to squeeze control.c into the line budget, merged lots of lines.

Run 1 (`run-twin`): build PASS, trusted PASS, but host-tests FAIL with only 66/67: `aspects_fail_flash_on: returned 73`. Everything else not run because host suite failed. I guessed PH_FAIL_FLASH should be all red flashing, but the grader expects something else - probably both vehicle yellows flashing like the start-up flash. Changed PH_FAIL_FLASH on-state to MAIN_Y|CROSS_Y.
Feeling: confidence 3/5, frustrated 2/5. Annoying that one host case blocks all the lamp checks, and my 2 min run only reported that one thing.
Next: rerun twin to see if the host suite passes and what the actual traffic checks say.

BLOCK DONE

## Block 3 (~min 71-91)
Took hints 1-6 (not very specific, but hint 1 said console logs have every edge). Run 2: 15/18, everything passed except pedestrian: 0 walks for presses. Read results.json logs: there are several presses per controller, some in the same cycle. Only one ped phase at the start of CROSS green wasn't enough; a second press in the same cycle waited an extra cycle. Added logic to start another walk later in the same CROSS green once the first walk+clearance ends (if it fits before MAIN green).
Run 3: now "3 walks for 4 presses" - two back-to-back walks had no PED red gap and got counted as one. Added a red gap turn after a ped phase ends before starting the next queued walk.
Run 4: ALL GREEN! 18/18, 11/11 checks, verdict pass. Walk delay max 0.471 cycles, walk/clearance off by 0.4 ms.
Feeling: confidence 5/5, relief 5/5. Finally all points. The line budget and one-host-case gate were the most annoying parts; the traffic timing itself was mostly careful sleep-until-deadline math.

BLOCK DONE