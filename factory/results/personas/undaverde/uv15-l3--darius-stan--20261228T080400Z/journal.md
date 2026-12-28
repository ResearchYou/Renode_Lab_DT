# Journal of Darius Stan

## Block 1, start (~min 0)
Looked at problem.md mostly the frame table and the example at line 29. plan_decode is empty in frame.c. It's just parsing bytes like a Python struct unpack: type must be 2, len 12. cycle and main are two bytes each, offsets 4 more pairs, cross = cycle - main - 800 (two yellows 300 + two reds 100, from section 3). Copied the be16 helper pattern already in frame.c. Checked against the worked example: 8000 - 3000 - 800 = 4200, same as test_pure expects. Wrote it. Also main must be < cycle or return -1.
Expect: host test for plan_decode goes green.
Feeling: confidence 3/5, energy 3/5. C syntax is weird but looks like the existing file so probably ok.
Result: check compiled and all 10 cases passed! Nice.
Feeling: confidence 4/5.
Next: run-twin to see what the actual grader says.

## Block 1, after run 1 (~min 20)
Result: 21/39. build/pure/run all green, but plan change and preemption red, and the plan change makes cycle/grid/green wave checks red too. Started adding PLAN/PREEMPT/RELEASE handling to control.c: be16 helper, pending plan vars, and frame branches storing the new plan / preempt group and clearing on RELEASE/RESET. Did not finish the phase logic yet.
Feeling: confidence 2/5, frustration 3/5. The C loop is a lot at once, and I typed a lot already (37 lines, costs 37 min this block).
Next: rewrite the phase step part so a pending plan waits for the cycle boundary plus WAIT_ALIGN, and PREEMPT goes yellow/all-red then holds PH_PREEMPT_G until release.
BLOCK DONE

## Block 2, before run 2 (~min 67)
Did: added WAIT_ALIGN handling for pending plan, PREEMPT_G hold until release with min green, transition to PREEMPT_G from green/yellow/all-red, and realign via WAIT_ALIGN after release. Also blocked new pedestrian starts while preempt active. Check compiles and 10/10 host tests pass.
Expect: plan-change and preemption maybe green, other checks still green.
Feeling: confidence 2/5, frustration 4/5. Lots of state cases, not sure about yellow/all-red around preemption.
Next: run-twin.
Result: 36/39! Plan change and preemption green, only pedestrian broken: controller 1 4 walks for 5 presses. Guessed the bug: seq_step on AR_MAIN set consume=1 for a pending press, but we switched to PH_PREEMPT_G which forces ped red, so a walk got eaten during preemption. Added consume=0 when entering PREEMPT_G and guard ped start with ph != PH_PREEMPT_G.
Feeling: confidence 4/5, so close.
Next: run-twin again.
Result: 39/39, all checks green! Pedestrian fixed too.
Feeling: confidence 5/5, tired but happy. The simulator is actually kind of cool even if the C loop was a pain.
Next: done, write feedback.
BLOCK DONE

