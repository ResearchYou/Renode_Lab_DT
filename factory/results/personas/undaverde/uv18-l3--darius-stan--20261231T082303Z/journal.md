# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md for the examples. Saw plan_decode is the only empty function and there's a test example. Copied the be16 helper and filled in plan_decode in frame.c: check type == PLAN, len == 12, main < cycle, cross = cycle - main - 800, offsets big-endian. Not sure about the 800 constant but the worked example says two yellows 300 and two reds 100 so 800.
Expect: check passes the plan_decode case.
Result: check green, 10 cases 0 failed. Nice, first try. The 15 lines used up most of my pace though.
Next: submit to the twin to see the actual verdict.

## Block 1, run 1 (~min 18)
Submitted to the twin. Host tests all 85 pass. Score 24/39, 13/19 checks. Level 2 checks mostly green except cycle/grid/green-wave/silence, and plan-change fails because the PLAN frame at 44.921 s is ignored. Preemption shows PASS somehow (maybe lucky). The failing cycle says MAIN green 2973 ms vs new plan 3165 ms: the controller is still on the old plan.
Feeling: confidence 3/5, frustration 2/5. Mostly green already, but the control loop looks scary with pointers everywhere.
Next: need to actually handle PLAN in control.c (and maybe PREEMPT). Take a hint.
BLOCK DONE

## Block 2, start (~min 21)
Took hint 1, read centre.log. PLAN at 44.921 s: cycle 0x2601=9729, main 0x0c5d=3165, offsets 0,1225,2004,3173. Matches the failing check (limit 3165).
Edited control.c: added new_plan + have_new_plan, decode PLAN frames in the bus loop, and when seq_step goes to PH_G_MAIN with a pending plan, swap plan and go to PH_WAIT_ALIGN instead so it waits for the new grid. Hopefully that takes it at a cycle boundary.
Expect: plan-change / cycle / grid checks go green.
Feeling: confidence 4/5, these are like 15 lines.

## Block 2, run 2 (~min 38)
Result: 36/39! Plan/grid/wave/silence all green, only preemption left. This time the new seed had PREEMPT actually need holding: "the commanded green was off for 300.0 ms before RELEASE" - it went into yellow while preempted. Makes sense, I never handled PREEMPT/RELEASE in control.c.
FEELING: confidence 4/5, frustration 2/5. So close, one check.
Next: read the PREEMPT/RELEASE timing in centre.log and add a preempt hold: when PREEMPT set group, cut the green to CUT_GREEN_MS if conflicting, go through yellow/all-red, then stay in PH_PREEMPT_G until RELEASE, then yellow/allred and resync to grid. Pass preempt_group to seq_aspects instead of 0. Wrote that in.
Expect: preemption passes, 39/39.

## Block 2, run 3 (~min 57)
Result: 39 of 39 points, 19/19 checks, verdict pass. Preemption showed commanded green after 1510 ms and back after 0.492 of two cycles. Everything green.
Feeling: confidence 5/5, very relieved. It was mostly copying patterns from the existing control loop and a few hints/log reads. The C pointers were honestly not as bad as expected, I never had to write a pointer from scratch. "cool sim tho".
Next: done, write feedback.
BLOCK DONE