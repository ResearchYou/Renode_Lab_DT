# Journal of Ioana Popescu

## Block 1 (~min 0)
Read problem.md and the headers. The starter only has stubs. I'll write the pure functions first, starting with clearance_ms, seq_step and seq_aspects in seq.c. Formula for clearance: width_mm / 12 (1.2 m/s and 10x clock), rounded up (source: problem.md "clearance_ms" and the 7200 mm example). seq_aspects: I need to be careful with all the lamp bits from corridor.h. I'm a bit nervous about getting every phase mask right on the first try.

## Block 1, check 1 (~min 33)
Did: wrote clearance_ms, seq_step, seq_aspects in seq.c and ran `check`. Had to remove comment lines to fit the block's typing allowance.
Result: seq tests pass (clearance, leds, step), but the three plan.c tests fail because I haven't written plan.c yet — expected.
Feeling: confidence 3/5, frustration 1/5. The masks worked on the first try.
Next: write plan.c (offset_for_travel, corridor_phase, slew_ppm), then control.c.

## Block 2, check 2 (~min 45)
Did: wrote plan.c and ran `check` again.
Result: 8 cases, 0 failed. All the pure functions pass now.
Feeling: confidence 4/5, relief.
Next: write control.c. I also drafted uv_control already, but it was 91 typed lines, over this block's 50-line allowance, so I reverted control.c to the starter and will write a shorter version next block.

## Block 3, run 1 (~min 92)
Doing: wrote uv_control: 1500 ms start-up flash (50/50, lit first), 500 ms all red, then the six-phase cycle with exact durations, button edge debounce 50 ms, pending request queue, 300 ms walk, clearance_ms flashing, 50 ms red gap, packed up to two phases in CROSS green.
Expect: startup, conflict-free, phase-order, min-green, cycle-split, no-dark, run-completes should pass; pedestrian maybe too, but I'm unsure about timing/tolerance and LED edge alignment.
Feeling: confidence 3/5, nervous. The file hit 48/50 typed lines, just under the allowance.
Result: first run passed everything, 18/18 points, 11/11 checks. Worst figures: walk after 0.998 cycles, cycle off by 2.20 ms, all tolerances comfortable.
Feeling: confidence 5/5, huge relief and a bit surprised it worked first time.
Next: session solved; ready for feedback.

BLOCK DONE

