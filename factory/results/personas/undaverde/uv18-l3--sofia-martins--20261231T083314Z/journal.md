# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md carefully. Abbreviations I had to look for:
- CRC16 = not defined in statement, but frame.c already has crc16_ccitt_false, so it is given.
- SYNC, PLAN, PREEMPT, RELEASE, RESET are frame type names; "preemption" is not explained except as "an emergency vehicle needs one direction green".
- R11/R12 numbering: level 2 rules repeated from R1..R14.
- "bench milliseconds": bench runs 10x faster than street; clearance formula already in seq.c: (width_mm + 11)/12 -> I think that comes from 1.2 m/s at 10x => 12 mm per ms, rounded up.
- "grid": MAIN green must start when corridor_phase(corridor_time, offset_ms[node], cycle_ms) == 0.

Math for plan_decode: payload PLAN is 12 bytes: cycle (u16 BE), main (u16 BE), offsets[0..3] (four u16 BE).
cross_ms = cycle_ms - main_ms - 2*yellow(300) - 2*allred(100) = cycle_ms - main_ms - 800.
Error conditions from section 3: not type PLAN, len != 12, main >= cycle. Nothing else stated.
Example: cycle 8000, main 3000 => cross = 8000-3000-800 = 4200, matches test comment (cross is what is left).
Note: statement says "MAIN green is not shorter than the cycle" must fail, so main >= cycle fails; main == cycle also fails because not shorter.

Doing: write plan_decode in frame.c only first, and keep the level 2 loop untouched so I see the baseline. Expect: one host test still fails? No, plan_decode test passes, all host tests pass.
Feeling: confidence 3/5 with the maths, 2/5 with C bit/byte handling; slow with the control loop later.

Result of check: 10 cases, 0 failed. plan_decode passes the worked example (cross=4200).

## Block 1, run 1 (~min 18)
Doing: also added a small PLAN change handler in control.c: remember next_plan when plan_decode returns 0; adopt it only when entering PH_WAIT_ALIGN, and when the old cycle ends (AR_CROSS stepping to G_MAIN) switch to WAIT_ALIGN on the new plan so MAIN green lands on the new grid. I have NOT touched PREEMPT yet.
Math check for R11: old cycle may end up to one old cycle after PLAN; then next_grid on the new cycle adds at most one new cycle, so MAIN green on new grid within old+new <= two new cycles if cycles are similar. I hope that is what the grader draws.
Expect: plan-change may pass or fail depending on cycle sizes; preemption definitely still fails (seq_aspects gets 0).
Feeling: confidence 2/5 on plan change timing, curiosity about report.
Next: run-twin once to see which checks are red.

Result (run-01): 36/39, every check green except "Emergency preemption". Plan change passed with "new plan after 0.562 of the two cycles allowed", so my boundary logic is fine on this seed. Preemption failure says commanded green came 3726, 4980, 5792 ms after PREEMPT and on controller 3 the commanded green was "off for 299.9 ms before RELEASE". That second part makes sense: since I never handle PREEMPT, controller 3 was already showing the commanded group green, then its normal sequence turned it yellow for 300 ms right before RELEASE.
Feeling: confidence 4/5, happy that R11 passed first try; the 2500 ms limit is clear: yellow 300 + all red 100 + waiting for a pedestrian clearance must all fit, so I must switch to the preempt green as soon as min green and any running walk/clearance allow it.
Next block: implement PREEMPT/RELEASE in control.c only.
BLOCK DONE

## Block 2, run 2 (~min 22)
Doing: implement PREEMPT/RELEASE in control.c. Plan: remember requested group (0/1). While requested, in a green phase: if it is already the commanded group and no pedestrian walk/clearance is running, go straight to PH_PREEMPT_G (lamps stay the same green, so minimum green is not broken); if it is the other group, wait until elapsed >= 1300 ms (min green) and ped == PED_NONE, then yellow. Yellow 300 and all red 100 go through seq_step; at the transition to the next green, if preempt is requested and ped is done, enter PH_PREEMPT_G instead. If a ped phase is still clearing, stay in all red until it is done. On RELEASE, after at least 1300 ms in preempt green, go yellow of the held group, all red, then PH_WAIT_ALIGN to rejoin the grid. Pass pre_group to seq_aspects. Clear preempt state on RESET.
Math: worst entry = wait min green (<=1300) + yellow 300 + all red 100 = 1700 ms if no ped; with a ped clearance that started just before PREEMPT, walk 300 + clearance must finish inside 2500 - 400 = 2100, which matches the statement's note that 2500 ms covers the longest pedestrian clearance.
Expect: preemption check goes green, all 19 checks pass.
Feeling: confidence 3/5; the timing reasoning seems right but I worry about edge cases (pedestrian pressed during preempt, release during the 300 ms yellow).
Next: edit control.c then check then run-twin.

Result (run-02): check compiled clean (10/10 host). run-twin: 39/39 points, 19/19 checks, verdict pass! Emergency preemption: commanded green after 1676 ms (limit 2500), back after 0.488 of the two cycles allowed. Plan change 0.782 of two cycles (limit 1). All other checks green.
Feeling: confidence 5/5, relieved. The 1676 ms matches my worst-case estimate 1300+300+100 = 1700 ms almost exactly. I noticed the lab statement uses a lot of unexplained abbreviations (CRC, u16, u32, offsets, preemption, grid, slew) but the starter comments helped. Feedback to write next.
Next: write feedback.json.

BLOCK DONE

