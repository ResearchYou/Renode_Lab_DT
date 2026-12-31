# Journal of Cristian Neagu

## Block 1 (~min 27)
Doing: Read problem.md once and skimmed the starter headers/test. Filled in the pure functions in seq.c and plan.c: clearance = width/12 rounded up, the six-phase step with 300/100 timings and consume on AR_MAIN->G_CROSS, lamp masks with flash phases returning both yellows or dark, and the plan arithmetic (offset-2, corridor subtraction mod cycle, slew +/-600).
Expect: host sample tests green.
Result: `check` compiled and printed "tests: 8 cases, 0 failed". Typed 68 lines, which cost 27.2 minutes this block.
Feeling: confidence 3/5, frustration 2/5. Pure checks were easy to pattern-match; haven't touched the actual control loop yet so the emulator rules are still unknown.
Next: write uv_control with startup flash, fixed-cycle phases, and debounced button/pedestrian handling.
BLOCK DONE

## Block 2, run 1 (~min 62)
Doing: wrote compact uv_control with startup flash (1500 ms), all red (500 ms), six-phase fixed schedule from planned deadlines, 30 ms edge debounce for the button, and pedestrian walk/clear timing.
Expect: startup, phases, cycle and no-dark pass; maybe pedestrian still red.
Result: 15/18, only `pedestrian` failed. Lamps showed walks did happen, but presses at 14.546 s and 15.431 s both fell before the same CROSS green; my loop only consumed one request per cycle, so the second walk started at 22.95 s, 7.5 s after the press, over the 6149 ms limit.
Feeling: confidence 4/5, frustration 2/5. Everything else was green on the first twin run, and the failure was obvious once I looked at the timing.
## Block 2, run 2 (~min 66)
Doing: after the first walk ends, if another request is pending and we're still in CROSS green and another walk+clearance fits before MAIN green, start it immediately (pending--). Kept a PED-red tick between phases.
Expect: pedestrian green, all 18 points.
Result: run-twin passed 11/11 checks, 18/18 points; pedestrian "walk after at most 0.278 cycles", timing within 0.40 ms.
Feeling: confidence 5/5, frustration 1/5. Done in two runs; the check output naming the exact press time made the second press collision easy to spot.
Next: none, grade is 18/18.
BLOCK DONE