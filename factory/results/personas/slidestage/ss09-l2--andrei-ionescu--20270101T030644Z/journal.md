# Journal of Andrei Ionescu

## Block 1, run 1 (~min 40)
Doing: read starter and problem. Wrote a single TIM2 interrupt engine for moves, with my own line interpolation (Bresenham with forced endpoints) and the mark-edge position anchor. Homing is still a stub that just answers done so I can check the build and the line moves.
Expect: builds, host tests green, line path green, home/deadline fail.
Feeling: confidence 3/5, annoyance 2/5 - the block limit forced me to leave half the code for later.
Result: build green, host tests 114/114 green, no-loss and enable green, soft-limit green. As expected home is red because it is stubbed. Slip answered done instead of fault, stop not handled. The line/position/deadline failures are because the axes never homed to zero.
Feeling: confidence 3/5, frustration 3/5. The code builds and the timer engine does not lose steps.
Next: add homing, stop/fault braking and the reversal pause in the next block.

## Block 2, run 2 (~min 78)
Doing: added homing (fast 500, brake, back-off past bounce + 15, slow 100 with 5 ms closed check), stop/fault braking ramp, mark mismatch detection, and the 20 ms reversal pause.
Expect: home, path, position, reported green; stop and slip maybe green if the mark read is synchronized.
Feeling: confidence 3/5, annoyance 3/5 - the typing budget makes me split edits.
Next: check report and stage log if anything is still red.

## Block 2, run 5 (~min 78)
Doing: fixed homing to use sleeps for whole ticks instead of burning the emulated CPU, fixed DIR in hpulse (was forgetting to set direction on back-off), and fixed the uninitialised `now` in the reversal pause.
Result: 35 of 35, all checks green. CPU 27 s, well under the 430 s budget. Homes, line path, stop and slip all pass.
Feeling: confidence 5/5, satisfaction 4/5. Annoyed that the typing budget forced a split and that I burned two runs on the sleep/DIR bugs.
Next: nothing left.

BLOCK DONE

