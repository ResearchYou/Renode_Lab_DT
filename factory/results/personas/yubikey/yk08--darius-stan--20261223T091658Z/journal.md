# Journal of Darius Stan

## Block 1 (~min 0)
Read problem quickly, mostly the examples and the TODO comments in main.c. Looks like we only need to fill persist_state and restore_state. The comments literally describe what to do: build record, find blank slot, write it; if full erase and slot 0. Writing persist_state only first, like the problem says.

## Block 1, run 1 (~min 12)
Doing: wrote persist_state and nothing for restore_state yet (source: problem.md "How to work" and main.c comments).
Expect: builds, firmware runs, writes a record after each accepted AUTH, but the 3 power-cut checks still fail.
Result: built. 25/28, exactly the 3 checks the problem said would fail (LOW_NONCE_NOT_FULL expected counter 5 got 1, REPLAY_DISTANCE_2 and REPLAY_SAME_SEQ got OK after reset). Lots of scary "flash_controller Unhandled write" warnings but problem said they are harmless, and it still passed everything else. The flash writes look like they work (lots of warning lines after each OK AUTH).
Feeling: confidence 4/5, annoyance 2/5 at the wall of warning text in the log.
Next: write restore_state — find newest valid slot by highest counter, load it, erase sector 1, write record to slot 0, print restored counter.

BLOCK DONE

## Block 2, run 2 (~min 28)
Doing: wrote restore_state: scan all slots for valid record with highest counter, load it, erase sector 1, write it back to slot 0; erase only if none found (source: main.c TODO comment).
Expect: boot prints restored counter=4, all 28 checks pass.
Result: 28/28 checks passed! No compiler errors, no hints used. Boot log shows restored counter=4, then request 7 accepted with counter=5.
Feeling: confidence 5/5, happy 5/5. That was way easier than expected, the comments basically gave the answer.
Next: maybe look at the questions, but task is done.

BLOCK DONE

