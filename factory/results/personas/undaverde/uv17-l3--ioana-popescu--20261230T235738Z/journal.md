# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the whole problem.md once. Section 3 is the new pure function plan_decode; the other new stuff (new plan at boundary, preemption) is section 4 and I need to understand the control loop for that. Started with section 3 because it is concrete and the quick test says one case fails until it is written. I copied the big-endian helper be16 already in frame.c (source: firmware/src/frame.c). Wrote plan_decode checking type and len, reading cycle/main/offsets high byte first, checking main < cycle, and cross = cycle - main - 800 (two yellows 300 + two all red 100, source: problem.md section 3). Did not check for cycle smaller than 800, statement only lists the three error cases.
Expect: plan_decode test passes, though I don't know yet how to test the plan-change and preemption parts.
Result: check says 10 cases, 0 failed. Good.
Then I read control.c and seq.c closely. The control loop is a 1 ms state machine with clock sync, phases PH_G_MAIN..PH_AR_CROSS, a WAIT_ALIGN state that waits for the corridor grid, and PH_PREEMPT_G already in the enum/seq_aspects but never used. I still need to add PLAN/PREEMPT/RELEASE handling in the frame loop and safe transitions with yellow/all-red. Running the twin now to see the baseline report before changing control.c.
Feeling: confidence 2/5, a bit intimidated by the state machine. Next: run-twin baseline, then design plan change at cycle boundary and preemption transitions.

## Block 1, run 1 (~min 13)
Doing: ran the twin on the starter+plan_decode without touching control.c.
Expect: pure functions pass, plan-change and preemption fail, and probably cycle/grid checks fail because they expect the new plan.
Result: 21/39 points, 12/19 checks. pure functions 85/85 pass. plan-change 0 MAIN greens on new grid within 12662 ms; preemption commanded green off 300 ms before RELEASE at controllers 0 and 1 (looks like a yellow cut into the preempt? maybe the grader treats the yellow as commanded green off, need hold until RELEASE). All the old level 2 cycle/grid/gradual/wave/silence checks fail because they are judged against the new plan that I ignore. Report says limit 12662 ms (two new cycles of ~6331 ms), MAIN expected 1738 ms.
Feeling: confidence 2/5, but at least I know the report works and the level 2 code is intact otherwise. Next block: add PLAN/PREEMPT/RELEASE handling in control.c.
BLOCK DONE

## Block 2, plan change code (~min 20)
Looked again at control.c. In the frame handler I added a PLAN branch: plan_decode into next_plan and set plan_pending (source: problem.md section 4 R11 and section 3). I apply next_plan only at the cycle boundary (when seq_step would enter PH_G_MAIN from AR_CROSS): switch plan and go to PH_WAIT_ALIGN so the next MAIN green waits for the new grid with all red, which is safe and within two new cycles. If a PLAN arrives while already in WAIT_ALIGN, I also take it and recompute grid_at (still all red, a safe boundary). I did not touch preemption yet.
Expect: plan-change and the old cycle/grid/wave/silence checks now judged against the new plan might pass. Preemption still fails. check first, then run-twin.
Feeling: confidence 2/5, worried whether waiting old cycle fits in two new cycles. Next: check, then run.

## Block 2, run 2 (~min 44)
Result: check passed 10/10. run-twin gave 36/39, 18/19 checks. plan-change PASS ("new plan after 0.752 of the two cycles allowed"), and cycle-split, corridor-offset, slew-limit, green-wave, holdover-silence all fixed. Only preemption fails: commanded green off for 300 ms before RELEASE at each controller, which is just the normal yellow because I don't handle PREEMPT yet.
Feeling: confidence 4/5 now. Next: implement PREEMPT/RELEASE and PH_PREEMPT_G safe transitions.

## Block 3, preemption code (~min 44)
Added preempt_req/held_group/resync state, and a PREEMPT/RELEASE handler in the bus loop, plus cleared them on RESET/fault. Added the PH_PREEMPT_G branch and the WAIT_ALIGN entry into preemption, and updated seq_aspects so PH_PREEMPT_G with group CROSS shows the pedestrian mode (source: header comment for seq_aspects). I then ran out of typing allowance (57 lines, 7 over): I had to delete the PREEMPT/RELEASE handler block to fit under 50 (now 48 typed lines) and will add it back next block. The green-cut logic in the normal cycle branch is still not written, so no run yet.
Feeling: confidence 3/5, annoyed at the line budget; worried about the normal branch edits. Next block: re-add handlers and rewrite the normal phase branch with cuts and preemption entry, then run.
BLOCK DONE

## Block 3 (harness says Block 2), preemption completed (~min 38)
Doing: put back the PREEMPT/RELEASE handler. In the normal phase branch: if commanded group is already green enter PH_PREEMPT_G and hold; if MAIN green and PREEMPT CROSS shorten main to CUT_GREEN_MS; if CROSS green and PREEMPT MAIN shorten cross to CUT_GREEN_MS but wait for pedestrian to finish (walk+clearance) before yellow; suppress AR_CROSS -> G_MAIN while a pedestrian is still clearing; when entering a normal green while preempt is pending go to PH_PREEMPT_G instead; after RELEASE resync goes Y then AR then WAIT_ALIGN to get back on grid. On RELEASE I stop preempt; min green from CUT_GREEN_MS.
Expect: preemption gives commanded green within 2500 ms, holds it until RELEASE (no 300 ms yellow before release), and returns to grid within two cycles. Risk: bugs in transition or min green.
Feeling: confidence 3/5, nervous. Next: check (passed 10/10), run-twin.
Result run 3: 30/39, phase-order and min-green and pedestrian broke, preemption says commanded green off 5045 ms before RELEASE and CROSS green followed by MG with no yellow. I looked at the lamp call: `uv_lamps(seq_aspects(ph, ped, flash, 0, clear_ms))` - the preempt_group argument was hardcoded to 0! So PH_PREEMPT_G always lit MAIN green even when CROSS was commanded (held_group 1). That explains CROSS green going straight to MAIN green, cut green, cut pedestrian flashing, and commanded CROSS green never on. Fixed to pass held_group. Expect phase-order/min-green/pedestrian back to pass and preemption to progress. Rerunning twin.
Feeling: confidence 3/5, that was a silly bug but the report pointed at it. Next: run-twin again (40 typed lines, under 50).
Result run 4: first attempt hit the wall-clock limit and was retried; the retry passed all 39/39 points, 19/19 checks, 17/17 task. Preemption PASS: commanded green after 1694 ms (limit 2500), back after 0.519 of the two cycles. Phase order, minimum green, pedestrian, and all level 2 checks pass too. plan-change PASS. Pure functions 85/85.
Feeling: confidence 5/5, relieved. I understand now: PREEMPT/RELEASE just need a hold state with safe yellow/all-red exits, and the hold state needs the right group passed to the lamp function. Next: done, session passed.
BLOCK DONE

