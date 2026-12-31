# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed the statement. plan_decode is literally reading 4 big-endian u16s and subtracting the two yellows + two all-reds (source: problem.md "The new pure function"). Also wired PLAN/PREEMPT/RELEASE into control.c: PLAN waits for the MAIN cycle boundary, PREEMPT cuts green and goes through yellow/all-red, RELEASE goes yellow/all-red back to WAIT_ALIGN. Expect host tests green; twin maybe plan/preempt mostly works. Feeling: tired but confident 3/5, frustration 1/5. Next: check.
Result: check 10/10 passed. Now running the twin to see the real report.
## Block 1, run 1 (~min 33)
Result: 36/39, everything green except pedestrian: 4 walks for 5 presses. Sneaky: when I redirect AR exit to PH_PREEMPT_G or WAIT_ALIGN, seq_step still returned consume=1 for the old G_CROSS, so a pending press got eaten and never walked. Clear consume in those branch overrides.
Feeling: annoyed at the one missing walk, confidence 4/5. Next: rerun twin.
## Block 1, run 2 (~min 36)
Result: 39/39 PASS, all checks green. Pedestrian fixed, plan change and preemption pass. Preemption commanded green after 0 ms this seed.
Feeling: relieved, 5/5. Done and going back to the pizza.
BLOCK DONE

