# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem, saw the examples and the table. There's a plan_decode function that does nothing, test says one case fails until it's written. Filled it in: check type/len, read 16-bit values big-endian, cross = cycle - main - 800, reject main >= cycle.
Expect: quick test goes green.
Result: check says 10 cases, 0 failed. Nice.
Took hint 1: says look at failing check text and PLAN/PREEMPT/RELEASE lines in centre.log. I don't have a run yet, so submitting once to see the verdict.
Feeling: confidence 3/5, not tired yet.
Next: run-twin, read the report like a verdict on Codeforces.
Result (run 1): 21/39. plan_decode passed (85/85 pure). Green wave, grid, cycle-split, plan-change and preemption fail because control.c still runs only the old plan and ignores PREEMPT/RELEASE.
Took hint 2 (already did plan_decode) and hint 3: keep new plan aside and start using it at a cycle boundary where a phase cannot get shorter.
Feeling: confidence 2/5, a bit overwhelmed by the big control.c. But at least the example test is green and there are clear verdict lines.
Next: add PREEMPT/RELEASE handling and apply PLAN at the cycle boundary.
BLOCK DONE

## Block 2, start (~min 20)
Doing: added PLAN storage until the next MAIN cycle boundary, and PREEMPT/RELEASE handling using PH_PREEMPT_G, with yellow/all-red on release and then wait for grid. Also wait for pedestrian clearance before changing.
Expect: compile fine, plan-change and preemption maybe green.
Result (run 2): 36/39! plan-change, green-wave, grid, silence all green. Only preemption fails now: commanded green came 3292/4200 ms after PREEMPT, limit 2500. It waits for the whole normal green instead of cutting it early.
Feeling: confidence 4/5, so close.
Next: cut the conflicting green at CUT_GREEN_MS when preemption is waiting.
Result (run 3): 39/39, all 19 checks pass! Emergency preemption commanded green after 1497 ms and back on grid within 0.64 cycles.
Feeling: confidence 5/5, honestly surprised it worked first try after that edit.
Next: done, collect the points for the team.
BLOCK DONE