# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Skimmed the starter first. It's a plain C state machine, no HAL in sight, at least the pure functions and control loop are readable. Read problem.md quickly: need plan_decode, plan change at cycle boundary, preemption hold/release. The existing seq/plan code looks like a level 2 reference. I'll write plan_decode and hack the loop directly, no need for extra abstraction layers here (though the if-chain is getting ugly). Not asking TA unless it fails.
Wrote plan_decode, pending-plan steering to the new grid at the next boundary, and preempt enter/hold/release in control.c. Host check: 10/10 pure tests pass. I still have the old cross_to_grid fallback (might bite after preempt release, will see). Run 1 next to see the real report.

## Block 1, run 1 (~min 40)
Doing: first full run of plan_decode + preemption + plan change, no hint used.
Expect: build/host green; maybe preemption or plan-change has an edge (release alignment, ped during preempt).
Feeling: confidence 3/5, mostly because the state machine is one big if-chain and I typed it fast.
Next: read which check fails first.
Result: 39/39, all 19 checks green on the first twin run. Preemption commanded green in 1596 ms, back in 0.574 of two cycles; new plan in 0.322 of two cycles. Host tests 85/85.
Feeling: confidence 5/5, satisfaction 5/5. The state machine is ugly but it works; in industry I'd still split that 200-line if-chain into a phase table. Tooling feedback: Renode is slow (3 min per run) but the report is clear, and not having CubeMX/HAL register access is odd at first, though the harness hides it.
Next: done; write feedback.

BLOCK DONE

