# Journal of Darius Stan

## Block 1 (~min 0-28)
Read problem statement, mostly the table and examples. Pure functions in rl_pure.c look done already (rl_admits and rl_aspect), so host-tests should pass. Started raillock.c level 2: added free_since timer per section so a circuit only counts free after 1 s (source: problem.md R6 / R4), added cancel state with approach check and 8.25 s lock timer field, and cancel answers accepted at once (source: problem.md R7). Still TODO in step_route: release section by section and actually end the cancel lock / release behind train. Didn't run yet because release logic not finished.
Feeling: confused by C structs, confidence 2/5, frustration 2/5. The problem is long, too much text.
Next: finish step_route release and run twin.
BLOCK DONE

## Block 2, before run 1 (~min 48)
Doing: rewrote step_route release to release first section only after seen + 1 s stable free + last section occupied, last section after seen + 1 s stable free, and cancel lock expires at 8.25 s if train never entered (source: problem.md R6/R7).
Expect: compile, maybe release/cancel green, maybe 30/30 if lucky.
Feeling: confidence 3/5, frustration 2/5. C pointers still scary but copy-paste works.
Result: 9/30. Cancel 4 had nobody in L but T1 stayed locked; I checked the approach with `in->free & BIT(...)` (true = free), so I locked on a free approach and released on occupied. Fix: negate it. That also blocked route 2 request afterwards.
Feeling: confidence 3/5, frustration 3/5. Silly logic bug, Python brain says free is truthy.
Next: rerun after flipping the condition.

## Block 2, run 2 (~min 66)
Doing: flipped approach check to `!(in->free & BIT(approach_of[r]))` (occupied = lock).
Expect: cancel checks green, rest stay green.
Result: 30/30, all 13 checks pass. Fixed 6, broke 0.
Feeling: confidence 5/5, frustration 1/5. Cool sim tho. C wasn't that bad once the template was there.
Next: done, give feedback.
BLOCK DONE

