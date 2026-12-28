# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed the problem for the examples. It's like a judge: pure functions first. Wrote `clearance_ms` (width/12 rounded up), `seq_step` with the six phases and durations, and `seq_aspects` with the lamp masks from section 3. Run the quick check now.
Expect: host tests green.
Result: first check failed only my `plan.c` (still zeros). Fixed the three formulas (`offset_for_travel`, `corridor_phase`, `slew_ppm`), one compiler warning about indentation, then tests: 8 cases, 0 failed. The pure functions are green. The controller still shows all red because I have not touched `control.c`.
Feeling: confidence 3/5. The C formatting stuff is annoying but the formulas were just the examples from section 3.
Next: write the control loop with the start-up flash and the main cycle.
BLOCK DONE

## Block 2 (~min 39)
Wrote the control loop: 1500 ms yellow flash, 500 ms all red, then the six-phase cycle with absolute deadlines so delays don't pile up. No pedestrian handling yet. Submitting to the twin like a judge.
Expect: startup and cycle checks green, pedestrian red.
Result: run 1 failed host test on `PH_FAIL_FLASH` (I guessed ped red wrong, changing it to same as start-up flashing fixed 67/67). Run 2: 15/18 points, everything green except pedestrian (0 walks for 4 presses, forgot to read the button/run the walk state).
Feeling: confidence 4/5, almost all green, just the button left. Cycle off by 2.4 ms, good.
Next: handle button presses, debounce, walk 300 ms then flashing clearance.
BLOCK DONE

## Block 3 (~min 75)
Added button edge reading with a 30 ms debounce window so bouncing counts as one press, pending count decremented at GROSS green start, 300 ms walk then flashing clearance dark-first at 50 ms, wake-ups also at pedestrian events. Run check compiled, now submit to twin.
Expect: pedestrian check green, 18/18.
Result: run 3 missed some presses (only one walk per cycle when two presses arrived before the same CROSS green). Added an extra pending consume during CROSS green and 50 ms wakeups; run 4 got the counts off by a merger of back-to-back walks (added a short red gap), run 5 started a walk too late in CROSS green so its clearance got cut off by MAIN green (added a time-fit check before starting). Run 6: 18/18, all checks green, walk after at most 0.365 cycles.
Feeling: confidence 5/5, relieved. Done.
Next: nothing, lab passed.
BLOCK DONE