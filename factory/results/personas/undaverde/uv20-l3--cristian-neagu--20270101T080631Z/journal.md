# Journal of Cristian Neagu

## Block 1, start (~min 0)
Read problem and starter. plan_decode was a stub; filled it from the section 3 spec (frame type/len check, main < cycle, cross = cycle-main-800, big-endian offsets). In control.c I added PLAN/PREEMPT/RELEASE handling: pending plan applied at next MAIN boundary with shortened old greens, PREEMPT acquires via yellow/all-red holding until RELEASE, then aligns back to grid. Also rewrote cross_to_grid to pick a grid far enough for min green.
Expect: host tests pass, run gets plan-change and preemption maybe.
Feeling: confidence 3/5, frustration 1/5. Long spec, moving fast.
Result: check compiled, 10/10 host tests pass (plan_decode test green). Typing hit 99 lines so this block cost ~40 min.
Next: run the twin in the next block to see the level 3 checks.

BLOCK DONE

## Block 2, run 1 (~min 40)
Doing: no code change since check passed; running the twin to see the real grade.
Expect: build and host tests green, plan-change and preemption maybe pass or show first red check.
Result: 38/39, only minimum green failed on controller 3 at 45.276s: green lasted 999.3 ms (limit 1000). Everything else including plan-change and preemption passed.
Feeling: confidence 4/5, frustration 1/5. One timing off-by-one.
Next: my cut-to-min-green was exactly 1000ms; bump MIN_GREEN_MS to 1100 for tick margin and rerun.

## Block 2, run 2 (~min 60)
Doing: bumped MIN_GREEN_MS 1000 -> 1100 and reran.
Result: 39/39, all 19 checks pass. Min green 1099.2 ms, preemption 721 ms, plan-change 0.320 cycles.
Feeling: confidence 5/5, frustration 0/5. Done, time for pizza.

BLOCK DONE

