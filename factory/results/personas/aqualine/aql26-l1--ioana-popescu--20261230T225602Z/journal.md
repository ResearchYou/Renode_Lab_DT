# Journal of Ioana Popescu

## Block 1 (~min 1-20)
Doing: read the whole problem statement once, then the starter control.c, control.h, registers.h, actions.c and test_control.c. Wrote all four functions in firmware/src/control.c following the formulas in problem.md: level hysteresis with overtemp stop, PI with integrator reset to 190 and anti-windup, turbidity latch with 2 s calm timer, alarm bits + state (source: problem.md "Your task").
Expect: host tests should pass.
Feeling: confidence 3/5, a bit nervous about the anti-windup order and the rounding, but the statement gives the exact pseudocode.
Next: run the host tests.
Result: first version was too long (112 typed lines, over the 50-line block allowance), so I compacted control.c to 49 lines; check passed all sample tests, including the PI step and fail-safe cases. The block cost 33.6 min because of the extra typing.
Feeling: confidence 4/5, relieved the host tests pass. Slightly annoyed that I had to squeeze the formatting.
Next block: run the twin.
BLOCK DONE

## Block 2 (~min 34)
Doing: host tests pass, so running the twin for the first time.
Expect: most checks should pass; I am unsure about the PI anti-windup timing and the alarm bits in the full plant.
Feeling: confidence 3/5, curious and a little nervous.
Result: all 47 of 47 points passed! Every check green, including chlorine-band 89%, failsafe-dose, anti-windup, interlock-invalid and level-hysteresis. The run took about 2.3 minutes (138.8 s).
Feeling: confidence 5/5, very relieved and honestly a bit surprised it worked on the first twin run. The compact code was not pretty but it matched the pseudocode exactly.
Next: session done, write feedback.
BLOCK DONE