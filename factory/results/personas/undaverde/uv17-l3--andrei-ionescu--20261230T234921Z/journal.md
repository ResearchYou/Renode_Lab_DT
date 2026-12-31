# Journal of Andrei Ionescu

## Block 1, before first check (~min 8)
Read the firmware first, then skimmed the problem (source: problem.md sections 3-4). Level 2 loop already has a disciplined clock and seq_step; I don't need to rewrite that. Wrote plan_decode (big-endian, len 12, main<cycle, cross = cycle-main-800) and added PLAN/PREEMPT/RELEASE to control.c: pending plan applied at all-red boundary or by cutting a green at 1300 ms, preemption waits min green + pedestrian clearance, runs yellow/all-red, holds PH_PREEMPT_G until release, then yellow/all-red to WAIT_ALIGN. Also made PH_PREEMPT_G cross show the ped signal.
Expect: host tests pass; twin may expose timing mistakes.
Feeling: confidence 3/5, frustration 1/5. Zephyr toolchain is different from CubeIDE but the logic is just a state machine.
Next: run check.

## Block 1, after run 1 (~min 40 by the typing meter)
Result: check 10/10 pure tests passed. First twin run: 39/39 points, 19/19 checks, pass. Plan change landed in 0.467 of the two cycles allowed; preemption green in 932 ms and back on grid in 0.469 cycles.
Feeling: confidence 5/5, frustration 2/5. Happy it passed first try, but this typing meter charging 40 minutes for 139 lines is ridiculous — in industry you don't get billed by diff lines. Zephyr itself was hidden behind the given harness; Renode is slower than my STM32 debugger but the report is useful.
Next: done.

BLOCK DONE

