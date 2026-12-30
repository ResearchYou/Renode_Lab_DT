# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md, mostly looked at rules and examples. First time seeing C firmware, lots of files. Took hint 4 early because lock.c is empty.

## Block 1, before run 1 (~min 35)
Doing: wrote pin_equal with a diff OR loop, wrote policy with 5 wrong -> 30 s lock, and lock_entry reads digits, extracts PIN nibbles, answers OPEN/WRONG/LOCKED. Copied the nibble shift idea from hint 4.
Expect: build and native-tests green, answers maybe green, bolt/lockout/battery/constant-time probably red.
Feeling: confidence 2/5, frustration 2/5. The register stuff is weird but hint 4 gave the exact code idea.
Next: submit and read the verdict.

## Block 1, after run 1 (~min 35)
Result: 12/17, 7/9 checks. Build, native-tests, answers, lockout and constant-time are GREEN. Bolt red ("the bolt never opened" — I never wrote HUB_BOLT). Battery red: after a cut with 5 wrong before it, expected LOCKED got WRONG — I boot with wrong=0 and don't use journal_open.
Feeling: confidence 4/5, frustration 2/5. Nice, online judge verdict was clear and I got most points on first submit.
Next: write the bolt (HUB_BOLT=1 on OPEN, close 5 s later with lock_tick/lock_next_ms) and save wrong count in the journal with journal_append and read it in lock_boot.
## Block 2, before run 2 (~min 55)
Doing: added bolt (HUB_BOLT=1 on OPEN, close after 5000 ms via lock_next_ms/lock_tick). Added journal: lock_boot calls journal_open and policy_boot with the saved wrong count; every count-worthy entry writes REC_TRY with wrong+1 or REC_OPEN before showing the answer.
Expect: bolt and battery-pull green, all checks pass.
Feeling: confidence 3/5, frustration 2/5. Journal API is given so just trusting it works; not 100% sure about writing the record before the answer.
Next: run the twin.

## Block 2, after run 2 (~min 55)
Result: 17/17, 9/9 checks, everything green. Bolt closes 5.000 s after OPEN, battery-pull passes, constant-time still 0.00 difference.
Feeling: confidence 5/5, frustration 1/5. Passed on second submit, way faster than expected. The sim thing is cool, but the problem text was long.
Next: done, write feedback.
BLOCK DONE