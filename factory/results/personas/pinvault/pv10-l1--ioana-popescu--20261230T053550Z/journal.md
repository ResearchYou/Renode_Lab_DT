# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom once. The task is a PIN lock; I only edit pin_check.c, policy.c, lock.c. Started with section "Where to start": pin_equal and policy.c, then the native tests. I have not used Zephyr or registers before, so I will go step by step.
Doing: pin_equal compares six digits with XOR and OR in a loop, no early return (source: problem.md "One time for every PIN" — I guessed this avoids leaking by timing). policy.c counts wrong entries and locks for 30000 ms on the 5th and after, resets on right; boot locks again if store says >=5 (source: problem.md "Lock-out" and "Battery").
Expect: sample tests pass.
Result: ran check, "all samples passed". Typed 12 lines this block.
Feeling: confidence 3/5, frustration 1/5. Good start, but I still have to figure out lock.c and the journal, which feels harder.
Next: next block, read journal.c and vault.h again and write lock.c skeleton with OPEN/WRONG.

## Block 2, start (~min 20)
Doing: wrote lock.c. On boot I open the journal, pass the saved wrong count to policy_boot and close the bolt. On an entry I read slot and six digits, build the expected digits from the PIN nibbles (my first time doing shifts like (pin >> 20) & 0xF), answer LOCKED if policy says so, else compare, append the journal record BEFORE writing HUB_RESULT (source: problem.md "Battery" — the record has to survive a cut at the answer), and open the bolt for 5000 ms on OPEN. lock_next_ms returns the bolt close time. I used the journal record's wrong field to save the row count.
Expect: build succeeds, answers/bolt/lockout maybe green, others still red.
Result: ran run-twin (PV_SEED=673421129). Everything passed: 9/9 checks, 17/17 points, verdict=pass. The constant-time check showed 0.00 instructions difference and bolt closed 5.000 s after OPEN. I was honestly surprised it all worked first try, especially the journal ordering and the nibble shifts, which I was unsure about.
Feeling: confidence 5/5, frustration 1/5. Happy and relieved.
Next: session passed; write feedback.

BLOCK DONE

