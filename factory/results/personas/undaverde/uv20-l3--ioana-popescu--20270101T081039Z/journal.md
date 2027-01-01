# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md once from top to bottom. It is level 3: plan change (R11) and preemption (R12).
I see plan_decode in frame.c is empty; section 3 says read type PLAN, len 12, cycle/main/offsets,
cross is cycle - main - 2 yellows(300) - 2 allreds(100). If main >= cycle return negative.
Nothing about CRC here because frame_parse already checked CRC before plan_decode is called.
Feeling: confidence 2/5, a bit anxious about the two new rules and no partner today.
Next: write plan_decode and run the sample tests.

## Block 1, check 1 (~min 2)
Did: wrote plan_decode in frame.c (source: problem.md section 3 and worked example in section 2).
For cross I subtracted 800: two yellows 300 and two all reds 100.
Expect: sample tests pass.
Result: "tests: 10 cases, 0 failed".
Feeling: confidence 3/5, good start.
Next: run the twin to see where the level 3 checks are red (probably plan-change and preemption).

## Block 1, run 1 (~min 22)
Expect: build and pure functions green; plan-change and preemption red.
Result: 21/39, 12/19 checks. Host tests 85/85 green (plan_decode works).
But many old level 2 checks are also red: cycle/MAIN green, grid, slew, green wave, silence.
They all start at 64.6 s. The report says PLAN arrived at 44.841 s. I think the new plan
was never applied, so the grader judges against the new plan while my controller still runs
the old one. Of course, plan_decode was returning -1 before and control.c ignores PLAN anyway.
Preemption also red (controller 0 green off 300 ms before RELEASE; controllers 1-3 late 2780..5140 ms).
Feeling: confidence 2/5, a bit overwhelmed that one missing piece breaks so many checks.
Next: block 2 read control.c carefully and add PLAN handling at cycle boundary, then PREEMPT.
BLOCK DONE

## Block 2, before run 2 (~min 40)
Did: read control.c closely. Added pending plan stored on PLAN frame; applied at next AR_CROSS
to MAIN green boundary, then WAIT_ALIGN on the new grid. Added preemption state PH_PREEMPT_G:
PREEMPT stores group, opposite green cut at CUT_GREEN_MS, yellow + all red then commanded green,
held until RELEASE; after RELEASE yellow, all red, then WAIT_ALIGN to rejoin grid. Also pass
preempt_group to seq_aspects (it was hardcoded 0 in starter). Pedestrian waits (ped == NONE)
before entering commanded green so a running walk/clearance finishes.
Typing: 48 lines this block, over my 25 pace, the harness says this block costs 38.4 min. Ouch,
I should write smaller changes and not use the whole allowance in one go.
Expect: plan-change goes green and old cycle/grid/wave checks come back green; preemption hopefully green.
Feeling: confidence 3/5, nervous about being late on time.

## Block 2, run 2 build failed (~min 42)
Result: build failed, control.c: expected declaration at end of input. I forgot a closing brace
after compacting the cut-green block. Fixed it, ran check (10 cases pass), then run-twin again.

## Block 2, run 3 (~min 47)
Result: 39/39, 19/19 checks pass, verdict pass. plan-change new plan after 0.893 of two cycles;
preemption commanded green after 1167 ms and back after 0.505 of two cycles.
Feeling: confidence 5/5, huge relief and a bit proud. The hard part was keeping the yellow,
all red and running pedestrian phase intact while still getting the commanded green in time.
Next: session is done; write feedback.
BLOCK DONE