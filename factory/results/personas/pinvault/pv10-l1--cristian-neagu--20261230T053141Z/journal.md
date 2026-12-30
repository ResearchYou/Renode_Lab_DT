# Journal of Cristian Neagu

## Block 1 (~min 0-22)
Skimmed problem.md, wrote pin_equal with XOR accumulation (constant time), policy lock-out (fifth wrong -> 30 s from now, boot with wrong>=5 locks 30 s), and lock_entry with journal append before the answer and bolt timer of 5 s (source: problem.md sections 4-5). Native check passed all samples on first try.
Feeling: confidence 3/5, frustration 1/5. It built clean, nice. Not sure my lock_entry matches all the grader edge cases (empty slot, lock-out timing, battery cut mid-answer).
Next: run twin and look at first red check.

## Block 1, run 1
Result: 17/17, all 9 checks green on the first twin run. Constant-time diff 0.00 instructions, bolt 5.000 s, lockout and battery pull both pass.
Feeling: confidence 5/5, frustration 0/5. Hackathon mode: wrote it in one go, got the points, done.
Next: collect the leaderboard points and grab pizza.

BLOCK DONE