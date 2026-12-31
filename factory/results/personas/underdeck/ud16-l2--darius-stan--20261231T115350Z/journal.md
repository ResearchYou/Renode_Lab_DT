# Journal of Darius Stan

## Block 1 (~min 0)
Skimmed problem.md for the checks and examples; it's a lot of text. I only need to write health.c: detect stuck/missing baro, fault flags, descent speed, touchdown. Copied the logic straight from the spec: new sample when seq changes, count repeats (4 repeats = fault, 3 is ok), missing after 0.50 s, latch fault, descent -0.35, touchdown in failsafe when z <= -0.015. First time doing C files, hope it compiles.
Next: run the check command.

## Block 1 (~min 10)
Doing: wrote health.c, now running check before the twin.
Expect: maybe compiler errors because I don't really know C.
Result: all 15 sample tests PASS on first try. Surprised. Typing was 36 lines so this block is already at ~36 min.
Feeling: confidence 4/5, less tired suddenly.
Next: run the twin to see the real flights.

## Block 1 (~min 36)
Doing: running the twin, no code changes.
Expect: flight checks might pass or reveal something about the descent/landing.
Result: 16/16 checks, 30/30 points, both flights passed on the very first run! Missing baro detected 0.500 s after last sample, stuck detected 0.093 s after fault, landings at 49.2 s and 56.4 s. Honestly it was mostly copying sentences from problem.md into if statements; the simulator is cool.
Feeling: confidence 5/5, relieved, still not sure what a pointer is.
Next: done.

BLOCK DONE