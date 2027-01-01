# Journal of Darius Stan

## Block 1, start (~min 0)
Read problem.md and skimmed the code. Looks like level 2 already works, I just need `plan_decode` (easy) and preempt/plan change (looks hardware-y). First do plan_decode from the section 3 and the worked example: cross is cycle - main - 800 (two yellows 300 + two reds 100), matches 8000-3000-800=4200 in the test. I'll write that, run check to get at least the host test green.
Result: check says 10 cases, 0 failed. Nice, easy points.
Next: submit to the twin to see what's red. Feeling confidence 3/5.
Run 1 (seed 990333024): 21/39 points, 12/19 checks. Build, host tests, conflict, min green, pedestrian, flash all green. Failing: cycle/MAIN green, grid, slew, green wave, silence, plan-change, preemption. All the cycle/grid ones fail around t=60s, after the new PLAN at 44.6s — so I think they're all just because I don't apply the new plan yet. Preemption fails because the commanded green dropped for ~300ms before RELEASE (yellow, I guess) since there's no hold.
Feeling: okay, 21 points already, but the rest looks hard. Too much text in the report. Next block: apply PLAN frames and handle PREEMPT/RELEASE in control.c.
BLOCK DONE

## Block 2, start (~min 20)
Doing: in control.c I added PLAN handling (store next_plan, switch at end of AR_CROSS / cycle boundary, then WAIT_ALIGN to the new grid), PREEMPT (cut an opposite green to 1300ms so I still keep min green+yellow+allred, enter PH_PREEMPT_G, hold until RELEASE, then yellow, all red, WAIT_ALIGN back to grid). Guarded ped walk to only start in G_CROSS and not cut CROSS while a ped phase is running (source: problem.md R12).
Expect: plan-change and preemption checks go green, maybe grid too.
Result: run 2 (seed 1809442367): 36/39! Plan change, grid, slew, wave, silence all green now. Only preemption left: controller 1 commanded green came 2618 ms after PREEMPT (limit 2500), 118ms late. Probably because I only cut CROSS green when no ped is running, so when a ped phase was running I waited for the whole CROSS green.
Feeling: so close, 36/39. Confidence 4/5. Next: allow cutting CROSS green once the running ped finishes (not wait for the whole green).
BLOCK DONE

## Block 3, start (~min 60)
Doing: removed the ped==NONE condition on cutting CROSS green; now CROSS green can end after 1300 ms for preempt, but I hold the transition to yellow until the running pedestrian phase is done (source: R12 "running pedestrian phase walk and clearance finish first").
Result: run 3 still 36/39, controller 2 came 3258 ms. I think a new ped phase was still being started in CROSS green while preempt was pending, which made it wait.
Then: added `preempt_req < 0` so no new ped starts while preempt is waiting. Run 4 (seed 849311445): 39/39, all 19 checks pass! Preemption commanded green after 1039 ms, back in the wave after 0.46 cycles.
Feeling: great, done! Confidence 5/5.
BLOCK DONE