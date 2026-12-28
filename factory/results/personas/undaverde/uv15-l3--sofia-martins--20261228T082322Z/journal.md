# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and the four source files. Notes on wording I had to guess:
- "bench milliseconds": statement says bench is 10x faster than street, so times in the code are bench ms; OK.
- "slew" / "slew-limit": undefined in the statement. The code has slew_ppm() with comment "Rate correction: -200 ppm per ms of phase error, within +/-600 ppm", so I think slew is the small clock-rate correction. I will use that.
- "grid": the corridor cycle phase; MAIN green at offset_ms[node] mod cycle. offset_for_travel comment says "2 ms before it, modulo the cycle". OK.
- "R4", "R5", "R13", "R14" refer to levels 1 and 2 rules that are not listed in this statement, only summarised in section 4. I know R5 is probably the cycle/grid rule from the summary.
- "preemption": forcing one group green. `seq_aspects` already has PH_PREEMPT_G and preempt_group.
- "fail-safe" = PH_FAIL_FLASH.

Section 3 first: plan_decode. Maths: cross = cycle - main - 2*300 - 2*100 = cycle - main - 800. With test example 8000-3000-800=4200, matches.

## Block 1, before check (~min 8)
Doing: wrote plan_decode in frame.c: reject type != PLAN, len != 12, main >= cycle; parse big-endian cycle, main, 4 offsets; cross = cycle - main - 800.
Expect: host test passes.
Result: `check` says `tests: 10 cases, 0 failed` (logs/check-01.log). Good.
Feeling: confidence 3/5 (happy about the formula, less sure I did not miss a field validation), frustration 1/5.
Next: I will not touch control.c yet. I re-read section 4 and wrote the design for R11/R12 in the journal so I do not rush the C plumbing:
- PLAN frame: store a pending plan; adopt it only at the end of a full cycle (PH_AR_CROSS -> PH_G_MAIN boundary), then wait for the new grid (WAIT_ALIGN) so MAIN green starts at the new offset within 5 ms. My reading of "two cycles" is one old cycle to reach the boundary and one new cycle to align.
- PREEMPT: if commanded group is already green, switch straight to PH_PREEMPT_G. Otherwise finish a running pedestrian phase (walk + clearance), respect minimum green (CUT_GREEN_MS), let yellow 300 and all red 100 finish, then PH_PREEMPT_G with the commanded group. Hold until RELEASE.
- RELEASE: yellow of held group, all red, WAIT_ALIGN to the grid, then normal MAIN green. I think "within two cycles" is satisfied.
Unclear to me: whether a pedestrian phase during preemption of CROSS must be kept running in the same CROSS green or can wait; I will finish it before entering preempt, which the statement allows ("finish first").

## Block 2, before run 1 (~min 20+)
Doing: added level 3 handling in control.c. PLAN frames are decoded into a pending plan and adopted only at the end of AR_CROSS; if the new grid is not at that instant, the controller goes to PH_WAIT_ALIGN until the new grid. PREEMPT sets a requested group; same-group green switches straight to PH_PREEMPT_G, otherwise the loop waits for ped==NONE and at least CUT_GREEN_MS before yellow/all-red, then enters PH_PREEMPT_G with the commanded group. RELEASE leaves PH_PREEMPT_G through yellow of the held group, all red, then WAIT_ALIGN to the grid. RESET clears plan/preempt state. `check` compiles and passes 10/10 host cases.
Note: this edit was 58 typed lines, so the block was charged ~39 minutes (I was slower than the 30-line pace).
Expect: build ok, host-tests ok. I am not sure about plan-change and preemption yet.
Next: run-twin to see the first level 3 report.

## Block 2, after run 1 (~min 20+)
Result: all checks passed, 39/39 points (logs/run-01.log).
- `plan-change`: new plan after 0.835 of the two cycles allowed (limit 1).
- `preemption`: commanded green after 1690 ms (limit 2500); back after 0.504 of two cycles.
- Host tests: 85 of 85 pure-function cases.
Feeling: confidence 4/5 (pleasantly surprised it worked first try), frustration 1/5 (only the wording of "two cycles" and "slew" needed guessing).
Next: nothing to fix; session passed.

BLOCK DONE