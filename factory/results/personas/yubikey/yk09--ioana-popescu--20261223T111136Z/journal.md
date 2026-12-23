# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the whole problem once. My task is the two TODO functions `persist_state` and `restore_state` in `firmware/main.c`. The replay rules and flash record helpers are already written. The statement says to write `persist_state` first and run once even though the reset checks will still fail until `restore_state` exists.
Plan: implement `persist_state` now, copying the record helper style from the starter.

## Block 1, run 1 (~min 8)
Doing: wrote `persist_state`: build `rec` with `record_from_state`, find the first blank slot, or erase sector 1 and use slot 0 if none is blank, then `record_write` and print slot/counter (source: problem.md "Level 3", starter helper comments).
Expect: builds and writes a record after each accepted AUTH; the three power-cut checks still fail because `restore_state` is empty.
Result: build OK (only unused-function warnings for the restore helpers). Log shows `persisted slot=0 counter=1` up to `slot=3 counter=4`, then after reset it starts at counter 1 again because boot restores nothing. Exactly the 3 expected failures: LOW_NONCE_NOT_FULL, REPLAY_DISTANCE_2, REPLAY_SAME_SEQ. All other checks pass.
Feeling: confidence 3/5, frustration 1/5. Good, the flash writing works; I was a bit worried about the "fresh sector is not blank" trap, but the erase-and-use-slot-0 branch handled it since the log says slot=0.
Next: write `restore_state` in the next block: find newest valid record (highest counter), load it, print counter, compact sector 1 back to slot 0.

## Block 2, run 2 (~min 20)
Doing: wrote `restore_state`: scan all `RECORD_SLOTS`, skip invalid records with `record_valid`, read each valid slot and keep the one with the highest counter (`newest`); if none, reset counter/ring to zero. Then print the restored counter and, if a record was found, erase sector 1 and write `newest` back to slot 0 to compact.
Expect: boot prints restored counter=4; then LOW_NONCE_NOT_FULL answers counter 5 and the other reset replays are rejected; all 28 checks pass.
Result: all 28 checks passed! Boot printed `TOKEN: restored counter=4` and `persisted slot=1 counter=5` after the compact wrote slot 0. After reset LOW_NONCE_NOT_FULL got counter 5 OK, REPLAY_DISTANCE_2 and REPLAY_SAME_SEQ got ERR_REPLAY, and the run ended `ALL TOKEN SECURITY CHECKS PASSED`.
Feeling: confidence 5/5, frustration 1/5. It worked on the first try after writing the two functions. I'm relieved, and the comments in the starter explained the record helpers better than the long problem text.

BLOCK DONE