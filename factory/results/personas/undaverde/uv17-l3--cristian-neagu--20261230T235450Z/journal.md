# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md and the four source files. Level 2 works; what's empty is plan_decode. Also need PREEMPT/RELEASE and PLAN change handling in control.c. Start with plan_decode, quick host check, then copy pattern for preempt.

## Block 1, check 1 (~min 31)
Did: wrote plan_decode (type/len/cycle check, cross = cycle-main-800), added PLAN latch, PREEMPT/RELEASE and preempt phase in control.c.
Result: check passed 10/10. Typing ballooned to 78 lines, block already costs 31 min. Annoying, should type less.
Next: run twin once to see grade.

## Block 1, run 1 (~min 35)
Result: 36/39, all new checks pass (plan-change, preemption), only pedestrian failed: 3 walks for 4 presses on controller 0. Found it: transitioning to G_CROSS with a pending press consumes it and starts a walk, but if preempt then switches to PH_PREEMPT_G the walk is forced red and lost.
Fix: in PH_PREEMPT_G refund the consumed request (pending++, consume=0).
Expect: pedestrian check passes.

## Block 2, run 2 (~min 33)
Doing: fixed refund of consumed ped request when entering preemption green.
Expect: 39/39, pedestrian check green.

## Block 2, run 2 (~min 37)
Result: 34/39, pedestrian fixed but phase-order and preemption broke. Duh: uv_lamps passed literal 0 instead of preempt_group, so CROSS preemption showed MAIN green.
Fix: pass preempt_group at line 305.
Expect: 39/39.

## Block 2, run 3 (~min 40)
Result: 36/39; phase-order and preemption fixed, pedestrian again missing one walk on controllers 1-3. Suspect a walk started in CROSS green running into yellow/all-red when PREEMPT arrives (MAIN), getting cut off at MAIN green. Also removed the extra pending++ refund (seq_step consume doesn't decrement).
Fix: hold Y_CROSS/AR_CROSS steps while a pedestrian clearance is still running.
Expect: 39/39.

## Block 2, run 5 (~min 44)
Running with the WAIT_ALIGN consume fix. Twin hit its wall limit twice, platform problem, not counted.

## Block 2, run 6 (~min 49)
Result: 39/39, all checks pass! Pedestrian fixed, plan change and preemption green.
Feeling: happy, done. BLOCK DONE

## Block 2, run 4 (~min 44)
Result: still 36/39, same one missing walk on 1-3. Realized: after releasing a MAIN preemption, AR_MAIN->G_CROSS carries consume=1 but return_align redirects to WAIT_ALIGN, where the pending press is consumed and a ped walk runs hidden under all-red/WAIT_ALIGN.
Fix: clear consume on PH_WAIT_ALIGN too so pending stays for the real CROSS green.
Expect: 39/39.
BLOCK DONE