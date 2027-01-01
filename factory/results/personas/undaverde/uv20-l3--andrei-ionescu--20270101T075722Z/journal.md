# Journal of Andrei Ionescu

## Block 1 (~min 0-29)
Skimmed the starter code first. It already has a working level 2 loop, so I only need plan_decode and the PLAN/PREEMPT/RELEASE handling in control.c. Zephyr devicetree and west are new to me but I don't need to touch them; the harness hides all of that.

Implemented plan_decode (big-endian u16 fields, cross = cycle - main - 800), plus a pending-plan buffer applied at the AR_CROSS -> next MAIN green boundary with WAIT_ALIGN on the new grid. For preemption I added preempt_req/preempt_hold: same-group green switches to PH_PREEMPT_G keeping phase_start for min green, opposite green is cut at 1000 ms (after min green) through yellow/all red, running ped phases keep going through yellow/all red and must be clear before the preempt green; on RELEASE finish yellow/all red then WAIT_ALIGN to the grid. Passed preempt_hold==1 into seq_aspects for PH_PREEMPT_G. This is a big chunk of untested code, let's see if it even builds.

Expect: host tests pass including plan_decode. Then run twin to check startup/level2 and plan-change/preemption.
Feeling: confidence 4/5, annoyance 0/5. Zephyr names aren't an issue because the given code already compiles itself.
Next: run host tests / build.

## Block 1, run 1 (~min 29)
Did: host check (10/10) then run-twin.
Result: 36/39. Build, pure tests, all level 2 checks, plan-change and preemption pass. Only pedestrian fails: controllers 1-3 show 4 walks for 5 presses; the missing press is right around 16.3 s, exactly when the PREEMPT frame arrives (16.338 s). So it is my recovery path losing a pending request, not the base pedestrian logic.
Thought: on RELEASE I finish yellow, all red, then go WAIT_ALIGN on the grid. In AR_MAIN seq_step returns consume=1 expecting G_CROSS, but I redirect to WAIT_ALIGN; the loop then decrements pending and starts a walk while all-red is showing, so the request disappears. Need to clear consume when redirecting to WAIT_ALIGN.
Feeling: confidence 4/5, frustration 2/5. Classic off-by-one state machine bug; fix is one line.
Next: clear consume on the recovery redirect and rerun.

BLOCK DONE

## Block 2, run 2 (~min 29)
Did: set consume = 0 in the preemption-recovery path to WAIT_ALIGN so the redirected all-red phase does not steal a pending pedestrian request.
Expect: pedestrian check goes green, everything else stays green, 39/39.
Feeling: confidence 4/5, mild annoyance that one missing line caused the only failure.
Next: run-twin.

## Block 2, run 2 result
Result: 39/39, all 19 checks green (pedestrian fixed, nothing broken). Preemption commanded green after 0 ms in this seed and recovery well inside two cycles. Plan change passed at 0.394 of the window.
Feeling: confidence 5/5, satisfaction high; still think a real debugger would have found that pending-flag bug in 30 seconds instead of a 4-minute twin run.
Next: done, write feedback.

BLOCK DONE