# Journal of Cristian Neagu

## Block 1, start (~min 0)
Read problem.md and watch.c. Level 1 code is there, hooks empty. Need kind 3 overflow, kind 4 hang, cut/silent-death handling via store user words. Ran the untouched starter: record job ids are worker numbers not job ids, overflow comes in as kind 1, hang never recorded, silent death missing. Plan log confirms panic/illegal are faults inside jobs, and cut happens after 7 words of life 7's record.

## Block 1, run 2 (~min 20)
Did: added job hooks storing packed job id + newest seq in store word 80..82, map job id in fatal handler, treat stack check fail as kind 3, a 1 ms k_timer that sees a job run 90 ms and records kind 4, and at boot check stale markers and write kind 5 if no newer record. Expected: most failures fixed, maybe timer/overflow timing issues. Typing 86 lines.
Result: all 15 checks green, 36/36 on a fresh random seed. Overflow, supervision, cut and silent-death all pass. Feeling: great, confidence 5/5, impatience 0/5 — done in one shot, back to the pizza.
BLOCK DONE